//! Train the v5 policy model on bin/policy_data shards and score it against v4 and the greedy pick on the
//! held-out games.
//!
//!     policy_train --data data/policy --out rust/data/policy_v5.json [--ckpt data/policy/ckpt.bin]
//!                  [--budget 170] [--epochs 12] [--threads 4] [--hidden 128,64] [--dim 16] [--lr 0.002]
//!                  [--batch 256] [--wd 0.0001] [--min-count 3] [--partial-weight 1.0] [--no-gain] [--no-ctx]
//!     policy_train --data data/policy --eval rust/data/policy_v5.json      # score a saved model only
//!
//! Distillation (learn::distill, shards from bin/distill_data): `--offsets` adds each move's stored offset (what
//! the bot adds to the model's log P) to the model's score, so the model learns to make the bot pick the
//! search's move; `--init rust/data/policy_v5.json` starts from that model (its sizes, vocabulary and
//! normalisation); `--sharp k` trains on k times the bot's scores (a bot that plays its top move needs the
//! right order more than the right spread); `--anchor x` decays the weights toward the starting model instead of toward zero. The "v4"
//! columns of the report are then the bot's own pick (without the search), and "held_out_overruled" the
//! held-out positions where the search overruled the bot.
//!
//! With --ckpt the run stops after --budget seconds and picks up where it left off the next time it is started
//! with the same arguments; the model and the report (--report, default <out>.report.json) are written once the
//! last epoch is done. Epochs are chosen on the validation games (10-20% of the md5 split); the held-out games
//! (< 10%) are only scored at the end.

use std::collections::HashMap;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::time::Instant;

use lorcana::learn::data::{Data, F_LIVE, F_PARTIAL, F_S14};
use lorcana::learn::policy::{EncMove, PolicyNet, N_CTX, N_KINDS, N_ZONES};
use lorcana::learn::train::{backward, forward, init, set_xent, Adam, Cache, Dims, Lcg};
use lorcana::bot::nets::{KINDS, N_PHI};
use serde_json::{json, Value};

struct Enc {
    dims: Dims,
    /// per move: added to the model's score (distillation), or empty
    off: Vec<f32>,
    /// per move: may the training loss see it (distillation's --cands; empty = every move)
    cand: Vec<bool>,
    /// the loss's softmax reads the scores times this (distillation for a bot that plays its top move)
    sharp: f32,
    dense: Vec<f32>,
    cards: Vec<(u8, u32)>,
    moves: Vec<EncMove>,
    target: Vec<bool>,
    phi: Vec<f32>,
}

#[derive(Default, Clone, Copy)]
struct Score {
    n: f64,
    top1: f64,
    top3: f64,
    nll: f64,
    v4_top1: f64,
    v4_top3: f64,
    v4_nll: f64,
    greedy_top1: f64,
}

impl Score {
    fn json(&self) -> Value {
        let n = self.n.max(1.0);
        let r = |x: f64| (x * 1000.0).round() / 1000.0;
        json!({"positions": self.n as u64, "top1": r(self.top1 / n), "top3": r(self.top3 / n), "nll": r(self.nll / n),
               "v4_top1": r(self.v4_top1 / n), "v4_top3": r(self.v4_top3 / n), "v4_nll": r(self.v4_nll / n),
               "greedy_top1": r(self.greedy_top1 / n)})
    }
    fn add(&mut self, o: &Score) {
        self.n += o.n;
        self.top1 += o.top1;
        self.top3 += o.top3;
        self.nll += o.nll;
        self.v4_top1 += o.v4_top1;
        self.v4_top3 += o.v4_top3;
        self.v4_nll += o.v4_nll;
        self.greedy_top1 += o.greedy_top1;
    }
}

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

fn write_f32s(w: &mut impl Write, v: &[f32]) {
    w.write_all(&(v.len() as u64).to_le_bytes()).unwrap();
    let mut b = Vec::with_capacity(v.len() * 4);
    for x in v {
        b.extend_from_slice(&x.to_le_bytes());
    }
    w.write_all(&b).unwrap();
}

fn read_f32s(r: &mut impl Read) -> Vec<f32> {
    let mut n = [0u8; 8];
    r.read_exact(&mut n).unwrap();
    let n = u64::from_le_bytes(n) as usize;
    let mut b = vec![0u8; n * 4];
    r.read_exact(&mut b).unwrap();
    b.chunks(4).map(|c| f32::from_le_bytes(c.try_into().unwrap())).collect()
}

struct Ckpt {
    head: Value,
    params: Vec<f32>,
    adam: Adam,
    best: Vec<f32>,
}

fn save_ckpt(path: &Path, c: &Ckpt) {
    let tmp = path.with_extension("tmp");
    {
        let mut w = std::io::BufWriter::new(std::fs::File::create(&tmp).unwrap());
        let h = serde_json::to_vec(&c.head).unwrap();
        w.write_all(&(h.len() as u64).to_le_bytes()).unwrap();
        w.write_all(&h).unwrap();
        write_f32s(&mut w, &c.params);
        write_f32s(&mut w, &c.adam.m);
        write_f32s(&mut w, &c.adam.v);
        write_f32s(&mut w, &c.best);
    }
    std::fs::rename(&tmp, path).unwrap();
}

fn load_ckpt(path: &Path) -> Option<Ckpt> {
    let mut r = std::io::BufReader::new(std::fs::File::open(path).ok()?);
    let mut n = [0u8; 8];
    r.read_exact(&mut n).ok()?;
    let mut h = vec![0u8; u64::from_le_bytes(n) as usize];
    r.read_exact(&mut h).ok()?;
    let head: Value = serde_json::from_slice(&h).ok()?;
    let params = read_f32s(&mut r);
    let m = read_f32s(&mut r);
    let v = read_f32s(&mut r);
    let best = read_f32s(&mut r);
    let t = head["adam_t"].as_u64().unwrap();
    Some(Ckpt { head, params, adam: Adam { m, v, t }, best })
}

/// Scores positions `idx` with params `w` (in parallel).
fn evaluate(w: &[f32], e: &Enc, data: &Data, idx: &[usize], threads: usize) -> Score {
    let chunk = (idx.len() + threads - 1) / threads.max(1);
    let mut total = Score::default();
    if idx.is_empty() {
        return total;
    }
    let parts: Vec<Score> = std::thread::scope(|s| {
        let hs: Vec<_> = idx
            .chunks(chunk.max(1))
            .map(|ix| {
                s.spawn(move || {
                    let mut sc = Score::default();
                    let mut c = Cache::default();
                    for &i in ix {
                        let p = &data.pos[i];
                        let (m0, m1) = p.moves;
                        let s = forward(
                            w,
                            &e.dims,
                            &e.dense[p.dense..p.dense + e.dims.nd],
                            &e.cards[p.cards.0..p.cards.1],
                            &e.moves[m0..m1],
                            &e.phi[m0 * N_PHI..m1 * N_PHI],
                            &mut c,
                        );
                        let mut s = s;
                        if !e.off.is_empty() {
                            for (x, o) in s.iter_mut().zip(&e.off[m0..m1]) {
                                *x = (*x + o) * e.sharp;
                            }
                        }
                        let t = &e.target[m0..m1];
                        let (loss, _) = set_xent(&s, t);
                        let mut order: Vec<usize> = (0..s.len()).collect();
                        order.sort_by(|&a, &b| s[b].partial_cmp(&s[a]).unwrap().then(a.cmp(&b)));
                        let rank = order.iter().position(|&j| t[j]).unwrap();
                        sc.n += 1.0;
                        sc.top1 += (rank == 0) as u8 as f64;
                        sc.top3 += (rank < 3) as u8 as f64;
                        sc.nll += loss as f64;
                        sc.v4_top1 += t[p.v4_top as usize] as u8 as f64;
                        sc.v4_top3 += (p.v4_rank < 3) as u8 as f64;
                        sc.v4_nll += -p.v4_lp as f64;
                        sc.greedy_top1 += t[p.greedy_top as usize] as u8 as f64;
                    }
                    sc
                })
            })
            .collect();
        hs.into_iter().map(|h| h.join().unwrap()).collect()
    });
    for p in parts {
        total.add(&p);
    }
    total
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let data_dir = PathBuf::from(arg(&args, "--data").unwrap_or("data/policy"));
    let out = PathBuf::from(arg(&args, "--out").unwrap_or("rust/data/policy_v5.json"));
    let report = arg(&args, "--report").map(PathBuf::from).unwrap_or_else(|| out.with_extension("report.json"));
    let ckpt_path = arg(&args, "--ckpt").map(PathBuf::from);
    let budget: f64 = arg(&args, "--budget").map_or(f64::INFINITY, |s| s.parse().unwrap());
    let epochs: usize = arg(&args, "--epochs").map_or(12, |s| s.parse().unwrap());
    let threads: usize = arg(&args, "--threads").map_or_else(|| std::thread::available_parallelism().map_or(4, |x| x.get()), |s| s.parse().unwrap());
    let hidden: Vec<usize> = arg(&args, "--hidden").unwrap_or("128,64").split(',').map(|s| s.parse().unwrap()).collect();
    let dim: usize = arg(&args, "--dim").map_or(16, |s| s.parse().unwrap());
    let lr0: f32 = arg(&args, "--lr").map_or(0.002, |s| s.parse().unwrap());
    let batch: usize = arg(&args, "--batch").map_or(256, |s| s.parse().unwrap());
    let wd: f32 = arg(&args, "--wd").map_or(1e-4, |s| s.parse().unwrap());
    let min_count: u64 = arg(&args, "--min-count").map_or(3, |s| s.parse().unwrap());
    let partial_w: f32 = arg(&args, "--partial-weight").map_or(1.0, |s| s.parse().unwrap());
    // --live-weight x: loss weight of the overlay's live-log positions (F_LIVE), on top of --partial-weight
    let live_w: f32 = arg(&args, "--live-weight").map_or(1.0, |s| s.parse().unwrap());
    let no_gain = args.iter().any(|a| a == "--no-gain");
    let no_ctx = args.iter().any(|a| a == "--no-ctx");
    let seed: u64 = arg(&args, "--seed").map_or(1, |s| s.parse().unwrap());
    let eval_model = arg(&args, "--eval").map(PathBuf::from);
    let init_model = arg(&args, "--init").map(PathBuf::from);
    let use_off = args.iter().any(|a| a == "--offsets");
    let anchor: f32 = arg(&args, "--anchor").map_or(0.0, |s| s.parse().unwrap());
    let sharp: f32 = arg(&args, "--sharp").map_or(1.0, |s| s.parse().unwrap());
    let t0 = Instant::now();

    // ---------------------------------------------------------------- data
    let mut data = Data::default();
    let mut shards: Vec<PathBuf> = std::fs::read_dir(&data_dir)
        .expect("--data folder")
        .filter_map(|e| e.ok().map(|e| e.path()))
        .filter(|p| p.to_string_lossy().ends_with(".bin.gz"))
        .collect();
    shards.sort();
    let mut off: Vec<f32> = vec![];
    for s in &shards {
        data.load_shard(s);
        if use_off {
            off.extend(lorcana::learn::distill::read_offsets(s).expect("--offsets: shard without its .off file"));
            assert_eq!(off.len(), data.moves.len(), "offsets file does not match its shard: {}", s.display());
        }
    }
    let dropped = data.dedup_views();
    let nd = data.nd;
    eprintln!("{} positions from {} shards ({} duplicate views dropped), {:.1}s", data.pos.len(), shards.len(), dropped, t0.elapsed().as_secs_f64());
    let is_partial = |i: usize| data.pos[i].flags & F_PARTIAL != 0;
    let train: Vec<usize> = (0..data.pos.len()).filter(|&i| data.pos[i].split == 0).collect();
    let val: Vec<usize> = (0..data.pos.len()).filter(|&i| data.pos[i].split == 1 && !is_partial(i)).collect();
    let eval_all = args.iter().any(|a| a == "--eval-all"); // score every position as held out (with --eval)
    let test_full: Vec<usize> = (0..data.pos.len()).filter(|&i| (data.pos[i].split == 2 || eval_all) && !is_partial(i)).collect();
    let test_s14: Vec<usize> = test_full.iter().copied().filter(|&i| data.pos[i].flags & F_S14 != 0).collect();
    let test_part: Vec<usize> = (0..data.pos.len()).filter(|&i| data.pos[i].split == 2 && is_partial(i)).collect();
    // the overlay's live logs (bin/policy_data --decisions): every held-out position, rebuilt hand or not
    let test_live: Vec<usize> = (0..data.pos.len()).filter(|&i| (data.pos[i].split == 2 || eval_all) && data.pos[i].flags & F_LIVE != 0).collect();
    eprintln!(
        "train {} ({} rebuilt-hand), validation {}, held out: {} full-hand ({} Set 14), {} rebuilt-hand",
        train.len(),
        train.iter().filter(|&&i| is_partial(i)).count(),
        val.len(),
        test_full.len(),
        test_s14.len(),
        test_part.len()
    );
    if !test_live.is_empty() {
        eprintln!("held out from the overlay's live logs: {}", test_live.len());
    }

    // ---------------------------------------------------------------- vocabulary and normalisation
    let start_model = eval_model.as_ref().or(init_model.as_ref());
    let (vocab, dmean, dstd, pmean, pstd, gain) = if let Some(m) = start_model {
        let net = PolicyNet::from_json(&serde_json::from_str(&std::fs::read_to_string(m).unwrap()).unwrap());
        (net.vocab.clone(), net.dmean.clone(), net.dstd.clone(), net.pmean.clone(), net.pstd.clone(), net.gain)
    } else {
        let mut cnt: HashMap<u32, u64> = HashMap::new();
        for &i in &train {
            let p = &data.pos[i];
            for &(_, c) in &data.cards[p.cards.0..p.cards.1] {
                *cnt.entry(c).or_default() += 1;
            }
            for &(_, c, t) in &data.moves[p.moves.0..p.moves.1] {
                for x in [c, t] {
                    if x != u32::MAX {
                        *cnt.entry(x).or_default() += 1;
                    }
                }
            }
        }
        let mut vocab: Vec<String> = cnt.iter().filter(|(_, &n)| n >= min_count).map(|(&c, _)| data.strings[c as usize].clone()).collect();
        vocab.sort();
        vocab.insert(0, "<unknown>".into());
        vocab.insert(0, "<none>".into());
        let mut ms = vec![0f64; nd];
        let mut ss = vec![0f64; nd];
        for &i in &train {
            let p = &data.pos[i];
            for j in 0..nd {
                let x = data.dense[p.dense + j] as f64;
                ms[j] += x;
                ss[j] += x * x;
            }
        }
        let n = train.len() as f64;
        let dmean: Vec<f32> = ms.iter().map(|m| (m / n) as f32).collect();
        let dstd: Vec<f32> = (0..nd).map(|j| ((ss[j] / n - (ms[j] / n).powi(2)).max(0.0).sqrt()).max(1e-3) as f32).map(|s| if s < 1e-2 { 1.0 } else { s }).collect();
        let mut pm = vec![0f64; N_PHI];
        let mut ps = vec![0f64; N_PHI];
        let mut nm = 0f64;
        for &i in &train {
            let p = &data.pos[i];
            for m in p.moves.0..p.moves.1 {
                for j in 0..N_PHI {
                    let x = data.phi[m * N_PHI + j] as f64;
                    pm[j] += x;
                    ps[j] += x * x;
                }
                nm += 1.0;
            }
        }
        let pmean: Vec<f32> = pm.iter().map(|m| (m / nm) as f32).collect();
        let pstd: Vec<f32> = (0..N_PHI).map(|j| ((ps[j] / nm - (pm[j] / nm).powi(2)).max(0.0).sqrt()) as f32).map(|s| if s < 1e-2 { 1.0 } else { s }).collect();
        (vocab, dmean, dstd, pmean, pstd, !no_gain)
    };
    let vidx: HashMap<&str, u32> = vocab.iter().enumerate().map(|(i, s)| (s.as_str(), i as u32)).collect();
    let smap: Vec<u32> = data.strings.iter().map(|s| vidx.get(s.as_str()).copied().unwrap_or(1)).collect();
    let cmap = |x: u32| if x == u32::MAX { 0 } else { smap[x as usize] };
    let ctx0 = nd - N_CTX;
    let init_net = init_model.as_ref().map(|m| PolicyNet::from_json(&serde_json::from_str(&std::fs::read_to_string(m).unwrap()).unwrap()));
    let (dim, hidden) = match start_model {
        Some(m) => {
            let n = PolicyNet::from_json(&serde_json::from_str(&std::fs::read_to_string(m).unwrap()).unwrap());
            (n.dims.d, vec![n.dims.h1, n.dims.h2])
        }
        None => (dim, hidden),
    };
    let e = Enc {
        dims: Dims { nd, z: N_ZONES, d: dim, v: vocab.len(), np: N_PHI, k: N_KINDS, h1: hidden[0], h2: hidden[1] },
        off,
        cand: vec![],
        sharp,
        dense: data.dense.iter().enumerate().map(|(i, &x)| {
            let j = i % nd;
            if no_ctx && j >= ctx0 { 0.0 } else { (x - dmean[j]) / dstd[j] }
        }).collect(),
        cards: data.cards.iter().map(|&(z, c)| (z, cmap(c))).collect(),
        moves: data.moves.iter().map(|&(k, c, t)| EncMove { kind: k & 0x7f, card: cmap(c), tgt: cmap(t) }).collect(),
        target: data.moves.iter().map(|&(k, _, _)| k & 0x80 != 0).collect(),
        phi: data.phi.iter().enumerate().map(|(i, &x)| {
            let j = i % N_PHI;
            if !gain && j < 4 { 0.0 } else { (x - pmean[j]) / pstd[j] }
        }).collect(),
    };
    // the dense block was already normalised per position by index; positions start at multiples of nd
    debug_assert!(data.pos.iter().all(|p| p.dense % nd == 0));
    data.phi = vec![];
    let dims = e.dims;
    let mut e = e;
    // --cands k: the loss compares only the k moves the bot scores highest with the starting model (the moves its
    // search tried); the rest stay where the starting model put them
    if let (Some(k), Some(n)) = (arg(&args, "--cands").map(|s| s.parse::<usize>().unwrap()), init_net.as_ref()) {
        let mut cand = vec![false; e.moves.len()];
        let mut c = Cache::default();
        for p in &data.pos {
            let (m0, m1) = p.moves;
            let s = forward(&n.params, &dims, &e.dense[p.dense..p.dense + nd], &e.cards[p.cards.0..p.cards.1], &e.moves[m0..m1], &e.phi[m0 * N_PHI..m1 * N_PHI], &mut c);
            let s: Vec<f32> = s.iter().zip(&e.off[m0..m1]).map(|(a, b)| a + b).collect();
            let mut order: Vec<usize> = (0..s.len()).collect();
            order.sort_by(|&a, &b| s[b].partial_cmp(&s[a]).unwrap().then(a.cmp(&b)));
            for &j in order.iter().take(k) {
                cand[m0 + j] = true;
            }
            for j in m0..m1 {
                if e.target[j] {
                    cand[j] = true;
                }
            }
        }
        e.cand = cand;
    }
    eprintln!("dims {:?}: {} parameters, vocabulary {}", dims, dims.n_params(), vocab.len());

    let sets = |w: &[f32], e: &Enc, data: &Data| -> Value {
        let mut by_kind = serde_json::Map::new();
        for k in 0..N_KINDS {
            let ix: Vec<usize> = test_full
                .iter()
                .copied()
                .filter(|&i| {
                    let p = &data.pos[i];
                    (p.moves.0..p.moves.1).any(|m| e.target[m] && e.moves[m].kind as usize == k)
                })
                .collect();
            if !ix.is_empty() {
                let s = evaluate(w, e, data, &ix, threads);
                by_kind.insert(KINDS[k].into(), json!({"n": s.n as u64, "top1": (s.top1 / s.n * 1000.0).round() / 1000.0, "v4_top1": (s.v4_top1 / s.n * 1000.0).round() / 1000.0}));
            }
        }
        json!({
            "held_out_set14_full_hand": evaluate(w, e, data, &test_s14, threads).json(),
            "held_out_full_hand": evaluate(w, e, data, &test_full, threads).json(),
            "held_out_rebuilt_hand": evaluate(w, e, data, &test_part, threads).json(),
            "held_out_live": evaluate(w, e, data, &test_live, threads).json(),
            "held_out_overruled": evaluate(w, e, data, &test_full.iter().copied().filter(|&i| data.pos[i].flags & lorcana::learn::distill::F_CHANGED != 0).collect::<Vec<_>>(), threads).json(),
            "held_out_full_hand_by_kind": by_kind,
        })
    };

    if let Some(m) = &eval_model {
        let net = PolicyNet::from_json(&serde_json::from_str(&std::fs::read_to_string(m).unwrap()).unwrap());
        assert_eq!(net.dims, dims);
        println!("{}", serde_json::to_string_pretty(&sets(&net.params, &e, &data)).unwrap());
        // --dump PATH: one line per held-out position (set live / full / rebuilt): rank of the human's move, its
        // probability and the model's top move, for breakdowns by game, deck and move kind
        if let Some(path) = arg(&args, "--dump") {
            let mut f = std::io::BufWriter::new(std::fs::File::create(path).unwrap());
            let mut c = Cache::default();
            let held: Vec<(usize, &str)> = test_live.iter().map(|&i| (i, "live"))
                .chain(test_full.iter().filter(|&&i| data.pos[i].flags & F_LIVE == 0).map(|&i| (i, "full")))
                .chain(test_part.iter().filter(|&&i| data.pos[i].flags & F_LIVE == 0).map(|&i| (i, "rebuilt")))
                .collect();
            for &(i, set) in &held {
                let p = &data.pos[i];
                let (m0, m1) = p.moves;
                let s = forward(&net.params, &e.dims, &e.dense[p.dense..p.dense + e.dims.nd], &e.cards[p.cards.0..p.cards.1],
                                &e.moves[m0..m1], &e.phi[m0 * N_PHI..m1 * N_PHI], &mut c);
                let t = &e.target[m0..m1];
                let (loss, _) = set_xent(&s, t);
                let mut order: Vec<usize> = (0..s.len()).collect();
                order.sort_by(|&a, &b| s[b].partial_cmp(&s[a]).unwrap().then(a.cmp(&b)));
                let rank = order.iter().position(|&j| t[j]).unwrap();
                let hum = order[rank];
                let mv = |j: usize| { let m = &e.moves[m0 + j]; json!({"kind": KINDS[m.kind as usize], "card": vocab[m.card as usize], "tgt": vocab[m.tgt as usize]}) };
                writeln!(f, "{}", json!({"set": set, "gid": p.gid.to_string(), "seat": p.seat, "turn": p.turn, "n_moves": m1 - m0, "rank": rank,
                    "p": (-loss).exp(), "human": mv(hum), "top": mv(order[0]), "v4_rank": p.v4_rank, "greedy_hit": t[p.greedy_top as usize]})).unwrap();
            }
        }
        return;
    }

    // ---------------------------------------------------------------- training
    let config = json!({"hidden": hidden, "dim": dim, "lr": lr0, "batch": batch, "wd": wd, "min_count": min_count,
                        "partial_weight": partial_w, "live_weight": live_w, "gain": gain, "ctx": !no_ctx, "epochs": epochs, "seed": seed,
                        "init": init_model.as_ref().map(|p| p.display().to_string()), "offsets": use_off, "anchor": anchor, "sharp": sharp});
    let mut ck = match ckpt_path.as_ref().and_then(|p| load_ckpt(p)) {
        Some(c) if c.head["config"] == config && c.params.len() == dims.n_params() => {
            eprintln!("resuming at epoch {} step {}", c.head["epoch"], c.head["cursor"]);
            c
        }
        _ => {
            let params = match &init_net {
                Some(n) => {
                    assert_eq!(n.dims, dims, "--init model's sizes differ");
                    n.params.clone()
                }
                None => init(&dims, seed),
            };
            Ckpt {
                head: json!({"config": config, "epoch": 0, "cursor": 0, "best_val": null, "best_epoch": null, "log": [], "adam_t": 0}),
                adam: Adam::new(params.len()),
                best: params.clone(),
                params,
            }
        }
    };
    let n_par = dims.n_params();
    while (ck.head["epoch"].as_u64().unwrap() as usize) < epochs {
        let epoch = ck.head["epoch"].as_u64().unwrap() as usize;
        let mut order = train.clone();
        let mut rng = Lcg(seed * 1_000_003 + epoch as u64);
        for i in (1..order.len()).rev() {
            let j = rng.below(i + 1);
            order.swap(i, j);
        }
        let steps = (order.len() + batch - 1) / batch;
        let mut cursor = ck.head["cursor"].as_u64().unwrap() as usize;
        let mut loss_sum = 0f64;
        let mut loss_n = 0f64;
        while cursor < steps {
            if t0.elapsed().as_secs_f64() > budget {
                break;
            }
            let frac = (epoch as f32 + cursor as f32 / steps as f32) / epochs as f32;
            let lr = lr0 * (0.1 + 0.9 * 0.5 * (1.0 + (std::f32::consts::PI * frac).cos()));
            let b = &order[cursor * batch..((cursor + 1) * batch).min(order.len())];
            let chunk = (b.len() + threads - 1) / threads;
            let w = &ck.params;
            let (e_ref, data_ref) = (&e, &data);
            let parts: Vec<(Vec<f32>, f64, f64)> = std::thread::scope(|s| {
                let hs: Vec<_> = b
                    .chunks(chunk.max(1))
                    .map(|ix| {
                        s.spawn(move || {
                            let mut g = vec![0f32; n_par];
                            let mut c = Cache::default();
                            let mut scratch = vec![];
                            let (mut ls, mut lw) = (0f64, 0f64);
                            for &i in ix {
                                let p = &data_ref.pos[i];
                                let (m0, m1) = p.moves;
                                let s = forward(
                                    w,
                                    &e_ref.dims,
                                    &e_ref.dense[p.dense..p.dense + nd],
                                    &e_ref.cards[p.cards.0..p.cards.1],
                                    &e_ref.moves[m0..m1],
                                    &e_ref.phi[m0 * N_PHI..m1 * N_PHI],
                                    &mut c,
                                );
                                let mut s = s;
                                if !e_ref.off.is_empty() {
                                    for (x, o) in s.iter_mut().zip(&e_ref.off[m0..m1]) {
                                        *x = (*x + o) * e_ref.sharp;
                                    }
                                }
                                if !e_ref.cand.is_empty() {
                                    for (x, &c) in s.iter_mut().zip(&e_ref.cand[m0..m1]) {
                                        if !c {
                                            *x = -1e4;
                                        }
                                    }
                                }
                                let (loss, mut ds) = set_xent(&s, &e_ref.target[m0..m1]);
                                if !e_ref.off.is_empty() {
                                    for x in ds.iter_mut() {
                                        *x *= e_ref.sharp;
                                    }
                                }
                                let wt = if p.flags & F_PARTIAL != 0 { partial_w } else { 1.0 }
                                    * if p.flags & F_LIVE != 0 { live_w } else { 1.0 };
                                for x in ds.iter_mut() {
                                    *x *= wt;
                                }
                                ls += (loss * wt) as f64;
                                lw += wt as f64;
                                backward(w, &e_ref.dims, &e_ref.cards[p.cards.0..p.cards.1], &e_ref.moves[m0..m1], &ds, &c, &mut g, &mut scratch);
                            }
                            (g, ls, lw)
                        })
                    })
                    .collect();
                hs.into_iter().map(|h| h.join().unwrap()).collect()
            });
            let mut g = vec![0f32; n_par];
            let mut wsum = 0f64;
            for (pg, ls, lw) in parts {
                for i in 0..n_par {
                    g[i] += pg[i];
                }
                loss_sum += ls;
                loss_n += lw;
                wsum += lw;
            }
            let inv = 1.0 / wsum.max(1e-9) as f32;
            for x in g.iter_mut() {
                *x *= inv;
            }
            ck.adam.step(&mut ck.params, &g, lr, wd);
            if anchor > 0.0 {
                let w0 = &init_net.as_ref().unwrap().params;
                for (x, x0) in ck.params.iter_mut().zip(w0) {
                    *x -= lr * anchor * (*x - x0);
                }
            }
            cursor += 1;
        }
        ck.head["cursor"] = json!(cursor);
        ck.head["adam_t"] = json!(ck.adam.t);
        if cursor < steps {
            eprintln!("epoch {epoch}: step {cursor}/{steps}, train loss {:.4} (this run), out of time", loss_sum / loss_n.max(1.0));
            break;
        }
        let v = evaluate(&ck.params, &e, &data, &val, threads);
        let vnll = v.nll / v.n.max(1.0);
        let line = json!({"epoch": epoch, "val_top1": (v.top1 / v.n * 1000.0).round() / 1000.0, "val_nll": (vnll * 1000.0).round() / 1000.0,
                          "v4_val_top1": (v.v4_top1 / v.n * 1000.0).round() / 1000.0, "secs": t0.elapsed().as_secs_f64().round()});
        eprintln!("{line}");
        ck.head["log"].as_array_mut().unwrap().push(line);
        if ck.head["best_val"].as_f64().map_or(true, |b| vnll < b) {
            ck.head["best_val"] = json!(vnll);
            ck.head["best_epoch"] = json!(epoch);
            ck.best = ck.params.clone();
        }
        ck.head["epoch"] = json!(epoch + 1);
        ck.head["cursor"] = json!(0);
    }
    if let Some(p) = &ckpt_path {
        save_ckpt(p, &ck);
    }
    if (ck.head["epoch"].as_u64().unwrap() as usize) < epochs {
        eprintln!("checkpoint saved; run again to continue ({:.0}s)", t0.elapsed().as_secs_f64());
        return;
    }
    let res = sets(&ck.best, &e, &data);
    let meta = json!({"config": config, "best_epoch": ck.head["best_epoch"], "log": ck.head["log"], "results": res,
                      "train_positions": train.len(), "dense_ctx": N_CTX});
    let net = PolicyNet::new(dims, ck.best.clone(), vocab, [dmean, dstd, pmean, pstd], gain, meta.clone());
    std::fs::write(&out, serde_json::to_string(&net.to_json()).unwrap()).unwrap();
    std::fs::write(&report, serde_json::to_string_pretty(&meta).unwrap()).unwrap();
    println!("{}", serde_json::to_string_pretty(&res).unwrap());
}
