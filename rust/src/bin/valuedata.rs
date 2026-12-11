//! Training data for the value model (src/value): positions as each player sees them, labelled with who won.
//!
//!     valuedata selfplay --games 20000 --seed 1 --threads 4 --out data/value/self [--bots cody,matt,mooo] [--every 3]
//!     valuedata selfplay --games 3000 --entries results/value-model/entries-search.json --out data/value/search
//!
//! --bots random: uniformly random legal moves.
//! --minutes M: start no new game after M minutes.
//! --entries: a JSON list of {"bot": roster name with search switch, "deck": ..}; each game is two different entries
//!   (search bots' full games, so the model sees how strong play converts setups into wins).
//!     valuedata replays data/replays --out data/value/human
//!
//! selfplay: bot-vs-bot games (each seat a random bot from --bots with a random named deck); every --every-th
//!   decision of each game is saved from both players' points of view.
//! replays: every duels.ink replay under the folder (match-history.json there adds the queue and played time); each
//!   decision's position is saved from the replay owner's point of view only (the other seat's hand is hidden).
//!
//! Output folder (read by tools/value_train.py), all gzip:
//!   dense.f32.gz  rows x N_DENSE little-endian f32 (value::DENSE_NAMES)
//!   rows.i32.gz   rows x 6: game index, turn, viewer seat, result (0 loss, 1 draw, 2 win), viewer is moving (0/1), tokens
//!   tok.u32.gz    the card bag, row after row: zone << 16 | card (index into vocab.json)
//!   base.f32.gz   rows x 3 baselines: win_prob(evaluate, T=25) (the search's leaf), learned win logit (ai.learned),
//!                 human value net logit (results/baseline/value.json)
//!   vocab.json, games.jsonl (one line per game: index, id, source, played_at, queue, decks, bots, winner), meta.json
//! Replay data never goes in git: keep --out under data/ (gitignored).

use std::cell::RefCell;
use std::collections::HashMap;
use std::io::Write;
use std::path::Path;
use std::rc::Rc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use flate2::write::GzEncoder;
use flate2::Compression;
use lorcana::bot::eval::{evaluate, win_logit};
use lorcana::bot::human::{bot_config, HumanPolicy};
use lorcana::bot::nets::ink_vnet;
use lorcana::bot::roster;
use lorcana::bot::search::win_prob;
use lorcana::cards::{db, deck};
use lorcana::game::{Action, Game};
use lorcana::policy::{AskInfo, Choice, Policy, RandomPolicy};
use lorcana::replay::advisor::build_game;
use lorcana::replay::check::{apply_history, build_replay_game, history_for, load_history, walk};
use lorcana::rng::PyRandom;
use lorcana::state::Uid;
use lorcana::value::{observe, DENSE_NAMES, N_DENSE, ZONE_NAMES};
use serde_json::{json, Value};

struct Row {
    dense: [f32; N_DENSE],
    cards: Vec<(u8, &'static str)>,
    base: [f32; 3],
    turn: i32,
    viewer: u8,
    moving: bool,
}

fn row(g: &Game, p: u8) -> Row {
    let o = observe(g, p);
    Row {
        dense: o.dense,
        cards: o.cards,
        base: [
            win_prob(evaluate(g, p), 25.0, 0.0) as f32,
            win_logit(g, p) as f32,
            ink_vnet().logit(g, p) as f32,
        ],
        turn: g.turn,
        viewer: p,
        moving: g.active == p,
    }
}

struct Sink {
    dense: GzEncoder<std::fs::File>,
    rows: GzEncoder<std::fs::File>,
    tok: GzEncoder<std::fs::File>,
    base: GzEncoder<std::fs::File>,
    games: std::io::BufWriter<std::fs::File>,
    vocab: HashMap<&'static str, u32>,
    vocab_list: Vec<&'static str>,
    n_rows: usize,
    n_games: usize,
}

impl Sink {
    fn new(dir: &str) -> Sink {
        std::fs::create_dir_all(dir).expect("create --out folder");
        let gz = |n: &str| GzEncoder::new(std::fs::File::create(Path::new(dir).join(n)).expect("write"), Compression::fast());
        Sink {
            dense: gz("dense.f32.gz"),
            rows: gz("rows.i32.gz"),
            tok: gz("tok.u32.gz"),
            base: gz("base.f32.gz"),
            games: std::io::BufWriter::new(std::fs::File::create(Path::new(dir).join("games.jsonl")).unwrap()),
            vocab: HashMap::new(),
            vocab_list: vec![],
            n_rows: 0,
            n_games: 0,
        }
    }

    /// One game's rows; `winner` None is a draw.
    fn game(&mut self, info: Value, rows: &[Row], winner: Option<u8>) {
        let gi = self.n_games as i32;
        let mut info = info;
        info["index"] = json!(gi);
        info["rows"] = json!(rows.len());
        serde_json::to_writer(&mut self.games, &info).unwrap();
        self.games.write_all(b"\n").unwrap();
        self.n_games += 1;
        for r in rows {
            let res = match winner {
                Some(w) if w == r.viewer => 2,
                None => 1,
                _ => 0,
            };
            let head = [gi, r.turn, r.viewer as i32, res, r.moving as i32, r.cards.len() as i32];
            for x in head {
                self.rows.write_all(&x.to_le_bytes()).unwrap();
            }
            for x in r.dense {
                self.dense.write_all(&x.to_le_bytes()).unwrap();
            }
            for x in r.base {
                self.base.write_all(&x.to_le_bytes()).unwrap();
            }
            for &(z, id) in r.cards.iter() {
                let n = self.vocab.len() as u32;
                let v = *self.vocab.entry(id).or_insert_with(|| {
                    self.vocab_list.push(id);
                    n
                });
                self.tok.write_all(&(((z as u32) << 16) | v).to_le_bytes()).unwrap();
            }
            self.n_rows += 1;
        }
    }

    fn finish(self, dir: &str, extra: Value) {
        for mut e in [self.dense, self.rows, self.tok, self.base] {
            e.flush().unwrap();
            e.finish().unwrap();
        }
        let mut gw = self.games;
        gw.flush().unwrap();
        std::fs::write(Path::new(dir).join("vocab.json"), serde_json::to_string(&self.vocab_list).unwrap()).unwrap();
        let meta = json!({
            "dense_names": *DENSE_NAMES, "zones": ZONE_NAMES, "rows": self.n_rows, "games": self.n_games,
            "base_names": ["evaluate_wp25", "learned_logit", "human_vnet_logit"], "extra": extra,
        });
        std::fs::write(Path::new(dir).join("meta.json"), serde_json::to_string_pretty(&meta).unwrap()).unwrap();
        eprintln!("wrote {} rows from {} games to {dir}", self.n_rows, self.n_games);
    }
}

// ------------------------------------------------------------------ self-play
struct Recorder {
    inner: Box<dyn Policy>,
    buf: Rc<RefCell<Vec<Row>>>,
    rng: PyRandom,
    every: usize,
}

impl Policy for Recorder {
    fn typed_decisions(&self) -> bool {
        self.inner.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.inner.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.inner.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.inner.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if actions.len() > 1 && self.rng.randbelow(self.every) == 0 {
            let mut b = self.buf.borrow_mut();
            b.push(row(g, p));
            b.push(row(g, Game::opp(p)));
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        self.inner.decide(g, p, kind, default, uid)
    }
    fn last_ask(&self) -> Option<usize> {
        self.inner.last_ask()
    }
    fn options_shrunk(&mut self, asks: &[usize], len: usize) {
        self.inner.options_shrunk(asks, len)
    }
}

/// A bot by name: a roster name with its search switch ("zach+search:leaf=value,sims=36") through the roster, any
/// other name through bot_config as before (so the old dumps' bots play exactly as they did).
fn make_bot(name: &str, seed: u64) -> Box<dyn Policy> {
    if name == "random" {
        // uniformly random legal moves (fast bulk data, like fastsim)
        return Box::new(lorcana::policy::RandomPolicy::new(seed, None));
    }
    if name.contains("+search") || name.contains("-search") || bot_config(name).is_none() {
        let s = roster::resolve(name).unwrap_or_else(|e| panic!("{name}: {e}"));
        roster::build_spec(&s, seed)
    } else {
        Box::new(HumanPolicy::new(bot_config(name).unwrap(), seed))
    }
}

fn selfplay(args: &[String]) {
    let get = |k: &str| args.iter().position(|a| a == k).map(|i| args[i + 1].clone());
    let games: usize = get("--games").map(|x| x.parse().unwrap()).unwrap_or(1000);
    let seed: u64 = get("--seed").map(|x| x.parse().unwrap()).unwrap_or(1);
    let threads: usize = get("--threads").map(|x| x.parse().unwrap()).unwrap_or(4);
    let every: usize = get("--every").map(|x| x.parse().unwrap()).unwrap_or(3);
    let out = get("--out").expect("--out DIR");
    // --minutes M: start no new game after M minutes (the dump is written when the games in hand finish)
    let minutes: f64 = get("--minutes").map(|x| x.parse().unwrap()).unwrap_or(0.0);
    let bots: Vec<String> = get("--bots").unwrap_or("cody,matt,mooo".into()).split(';').flat_map(|b| {
        // "a,b,c" lists bots, but a search bot's settings hold commas too: split on ',' only outside "+search..."
        if b.contains("+search") { vec![b.to_string()] } else { b.split(',').map(String::from).collect() }
    }).collect();
    let decks: Vec<String> = match get("--decks") {
        Some(d) => d.split(',').map(String::from).collect(),
        None => db().deck_order.clone(),
    };
    // --entries file.json: [{"bot": .., "deck": ..}, ..]; each game draws two different entries (a bot keeps its
    // deck, as in the league) instead of a random bot and a random deck per seat
    let entries: Vec<(String, String)> = match get("--entries") {
        Some(f) => {
            let v: Value = serde_json::from_str(&std::fs::read_to_string(&f).expect("--entries")).expect("--entries json");
            v.as_array().expect("--entries: a list").iter().map(|e| (e["bot"].as_str().unwrap().to_string(), e["deck"].as_str().unwrap().to_string())).collect()
        }
        None => vec![],
    };
    let sink = Arc::new(Mutex::new(Sink::new(&out)));
    let next = Arc::new(AtomicUsize::new(0));
    let t0 = Instant::now();
    let hs: Vec<_> = (0..threads)
        .map(|_| {
            let (sink, next, bots, decks, entries) = (sink.clone(), next.clone(), bots.clone(), decks.clone(), entries.clone());
            std::thread::spawn(move || loop {
                let k = next.fetch_add(1, Ordering::SeqCst);
                if k >= games || (minutes > 0.0 && t0.elapsed().as_secs_f64() > minutes * 60.0) {
                    break;
                }
                let s = seed * 1_000_003 + k as u64;
                let mut rng = PyRandom::new(s);
                let (names, dn) = if entries.len() >= 2 {
                    let a = rng.randbelow(entries.len());
                    let b = (a + 1 + rng.randbelow(entries.len() - 1)) % entries.len();
                    ([entries[a].0.clone(), entries[b].0.clone()], [entries[a].1.clone(), entries[b].1.clone()])
                } else {
                    ([rng.choice(&bots).clone(), rng.choice(&bots).clone()], [rng.choice(&decks).clone(), rng.choice(&decks).clone()])
                };
                let first = rng.randbelow(2) as u8;
                let buf = Rc::new(RefCell::new(Vec::new()));
                let mk = |q: usize| -> Box<dyn Policy> {
                    Box::new(Recorder {
                        inner: make_bot(&names[q], s * 13 + q as u64 + 1),
                        buf: buf.clone(),
                        rng: PyRandom::new(s * 31 + q as u64 + 7),
                        every,
                    })
                };
                let (da, db_) = (deck(&dn[0]).unwrap(), deck(&dn[1]).unwrap());
                let mut g = Game::new([&da, &db_], [mk(0), mk(1)], s, Some(first));
                let w = g.play_game();
                let rows = buf.borrow();
                let info = json!({"id": format!("self:{s}"), "source": "selfplay", "bots": names, "decks": dn,
                                  "first": first, "winner": w, "turns": g.turn});
                let mut sk = sink.lock().unwrap();
                sk.game(info, &rows, w);
                if sk.n_games % (if entries.is_empty() { 1000 } else { 50 }) == 0 {
                    eprintln!("{} games, {} rows, {:.0}s", sk.n_games, sk.n_rows, t0.elapsed().as_secs_f64());
                }
            })
        })
        .collect();
    for h in hs {
        h.join().unwrap();
    }
    let sink = Arc::try_unwrap(sink).ok().unwrap().into_inner().unwrap();
    sink.finish(&out, json!({"bots": bots, "decks": decks, "entries": entries, "every": every, "seed": seed}));
    eprintln!("{games} games in {:.1}s", t0.elapsed().as_secs_f64());
}

// ------------------------------------------------------------------ replays
fn replays(args: &[String]) {
    let get = |k: &str| args.iter().position(|a| a == k).map(|i| args[i + 1].clone());
    let out = get("--out").expect("--out DIR");
    let folder = args
        .iter()
        .enumerate()
        .find(|(i, a)| !a.starts_with("--") && (*i == 0 || !args[i - 1].starts_with("--")))
        .map(|(_, a)| a.clone())
        .unwrap_or_else(|| "data/replays".into());
    let history = load_history(Path::new(&folder));
    let mut paths: Vec<String> = Vec::new();
    walk(Path::new(&folder), &mut |p| {
        let s = p.to_string_lossy().to_string();
        if s.ends_with(".replay.gz") {
            paths.push(s);
        }
    });
    paths.sort();
    let mut sink = Sink::new(&out);
    let t0 = Instant::now();
    let (mut bad, mut no_result, mut bad_pos) = (0, 0, 0);
    for (n, path) in paths.iter().enumerate() {
        let name = Path::new(path).file_name().unwrap().to_string_lossy().to_string();
        let (mut rec, ds) = match build_replay_game(Path::new(path), false) {
            Ok(x) => x,
            Err(_) => {
                bad += 1;
                continue;
            }
        };
        if let Some(h) = history_for(&history, &name) {
            apply_history(&mut rec, h);
        }
        let Some(w) = rec["winner"].as_i64().filter(|w| *w == 0 || *w == 1) else {
            no_result += 1;
            continue;
        };
        let mut rows = vec![];
        for d in ds.iter() {
            let st = &d["state"];
            let me = st["me"].as_i64().unwrap_or(0) as u8;
            let pols: [Box<dyn Policy>; 2] = [Box::new(RandomPolicy::new(1, None)), Box::new(RandomPolicy::new(2, None))];
            match build_game(st, pols, 1) {
                Ok(b) => rows.push(row(&b.game, me)),
                Err(_) => bad_pos += 1,
            }
        }
        let me = rec["players"].as_array().and_then(|ps| ps.iter().position(|p| p["me"] == json!(true))).unwrap_or(0);
        let info = json!({
            "id": rec["game_id"], "file": name, "source": if path.contains("account2") { "replay:account2" } else { "replay" },
            "played_at": rec["played_at"], "queue": rec.get("queue").cloned().unwrap_or(Value::Null),
            "decks": rec["players"].as_array().map(|ps| ps.iter().map(|p| p["deck_label"].clone()).collect::<Vec<_>>()),
            "me": me, "winner": w, "turns": rec["turns"][1],
        });
        sink.game(info, &rows, Some(w as u8));
        if (n + 1) % 500 == 0 {
            eprintln!("{}/{} replays, {} rows, {:.0}s", n + 1, paths.len(), sink.n_rows, t0.elapsed().as_secs_f64());
        }
    }
    eprintln!("skipped: {bad} unreadable replays, {no_result} without a result, {bad_pos} positions the sim can't build");
    sink.finish(&out, json!({"folder": folder, "unreadable": bad, "no_result": no_result, "bad_positions": bad_pos}));
}

// ------------------------------------------------------------------ score (Rust vs numpy check)
fn read_gz(path: &Path) -> Vec<u8> {
    use std::io::Read;
    let mut v = vec![];
    flate2::read::GzDecoder::new(std::fs::File::open(path).expect("open")).read_to_end(&mut v).unwrap();
    v
}

/// Print the model's logit for the first --n positions of a dump (one per line), from the dumped inputs.
fn score(args: &[String]) {
    let get = |k: &str| args.iter().position(|a| a == k).map(|i| args[i + 1].clone());
    let dir = args.first().expect("score DIR").clone();
    let n: usize = get("--n").map(|x| x.parse().unwrap()).unwrap_or(1000);
    let model = match get("--model") {
        Some(p) => lorcana::value::ValueModel::load(&p).unwrap(),
        None => lorcana::value::ValueModel::from_json(include_str!("../../data/value_model.json")).unwrap(),
    };
    let d = Path::new(&dir);
    let vocab: Vec<String> = serde_json::from_str(&std::fs::read_to_string(d.join("vocab.json")).unwrap()).unwrap();
    let vocab: Vec<&'static str> = vocab.into_iter().map(|s| &*Box::leak(s.into_boxed_str())).collect();
    let rows: Vec<i32> = read_gz(&d.join("rows.i32.gz")).chunks(4).map(|b| i32::from_le_bytes(b.try_into().unwrap())).collect();
    let dense: Vec<f32> = read_gz(&d.join("dense.f32.gz")).chunks(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
    let tok: Vec<u32> = read_gz(&d.join("tok.u32.gz")).chunks(4).map(|b| u32::from_le_bytes(b.try_into().unwrap())).collect();
    let mut t = 0usize;
    let out = std::io::stdout();
    let mut out = out.lock();
    for r in 0..n.min(rows.len() / 6) {
        let nt = rows[r * 6 + 5] as usize;
        let mut o = lorcana::value::Obs { dense: [0f32; N_DENSE], cards: vec![] };
        o.dense.copy_from_slice(&dense[r * N_DENSE..(r + 1) * N_DENSE]);
        for &x in &tok[t..t + nt] {
            o.cards.push(((x >> 16) as u8, vocab[(x & 0xFFFF) as usize]));
        }
        t += nt;
        writeln!(out, "{}", model.logit_obs(&o)).unwrap();
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(|s| s.as_str()) {
        Some("selfplay") => selfplay(&args[1..]),
        Some("replays") => replays(&args[1..]),
        Some("score") => score(&args[1..]),
        _ => eprintln!("usage: valuedata selfplay --games N --out DIR ... | valuedata replays FOLDER --out DIR"),
    }
}
