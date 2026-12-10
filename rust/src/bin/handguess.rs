//! The hand guesser (src/guess): training data, training, scoring.
//!
//!   handguess selfplay --games N [--seed S] [--threads T] [--bots cody,matt,mooo] --out FILE
//!   handguess replays DIR [--history DIR (default DIR)] [--shard K/M] --out FILE
//!   handguess train FILE.. [--epochs 8] [--lr 0.01] [--l2 1e-3] [--hidden H] [--no-cards] [--src 0|1] --out model.json
//!   handguess score FILE.. [--model model.json] [--src 0|1]
//!
//! Scores are on the held-out games (split by game hash): per-copy log loss, the share of the real hidden hand
//! in the model's top k cards, against every unseen card alike (uniform).

use std::sync::{Arc, Mutex};

use lorcana::guess::data::{self, Pos, TrainOpts, DECKS};
use lorcana::guess::HandModel;

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

fn files(args: &[String]) -> Vec<String> {
    let mut out = vec![];
    let mut i = 2;
    while i < args.len() {
        if args[i].starts_with("--") {
            i += if args[i] == "--no-cards" { 1 } else { 2 };
            continue;
        }
        out.push(args[i].clone());
        i += 1;
    }
    out
}

fn load(args: &[String]) -> Vec<Pos> {
    let src: Option<u8> = arg(args, "--src").map(|s| s.parse().unwrap());
    let mut ps = vec![];
    for f in files(args) {
        ps.extend(data::read(&f).unwrap_or_else(|e| panic!("{e}")).into_iter().filter(|p| src.map_or(true, |s| p.src == s)));
    }
    ps
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    match args.get(1).map(|s| s.as_str()) {
        Some("selfplay") => {
            let games: u64 = arg(&args, "--games").map_or(1000, |x| x.parse().unwrap());
            let seed0: u64 = arg(&args, "--seed").map_or(1, |x| x.parse().unwrap());
            let threads: usize = arg(&args, "--threads")
                .map(|x| x.parse().unwrap())
                .unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()));
            let bots: Vec<String> = arg(&args, "--bots").unwrap_or("cody,matt,mooo").split(',').map(String::from).collect();
            let out = arg(&args, "--out").expect("--out");
            let next = Arc::new(Mutex::new(0u64));
            let all = Arc::new(Mutex::new(vec![]));
            let hs: Vec<_> = (0..threads)
                .map(|_| {
                    let (next, all, bots) = (next.clone(), all.clone(), bots.clone());
                    std::thread::spawn(move || loop {
                        let i = {
                            let mut n = next.lock().unwrap();
                            *n += 1;
                            *n - 1
                        };
                        if i >= games {
                            break;
                        }
                        let s = seed0 * 1_000_003 + i;
                        let b0 = &bots[(s % bots.len() as u64) as usize];
                        let b1 = &bots[((s / 3) % bots.len() as u64) as usize];
                        let d0 = DECKS[((s / 7) % DECKS.len() as u64) as usize];
                        let d1 = DECKS[((s / 61) % DECKS.len() as u64) as usize];
                        let ps = data::selfplay_game([b0, b1], [d0, d1], s);
                        all.lock().unwrap().extend(ps);
                    })
                })
                .collect();
            for h in hs {
                h.join().unwrap();
            }
            let ps = all.lock().unwrap();
            data::write(out, &ps).unwrap();
            println!("{} positions from {games} games -> {out}", ps.len());
        }
        Some("replays") => {
            let dir = args.get(2).expect("replay folder");
            let out = arg(&args, "--out").expect("--out");
            let shard = arg(&args, "--shard").map(|s| {
                let (a, b) = s.split_once('/').unwrap();
                (a.parse::<usize>().unwrap(), b.parse::<usize>().unwrap())
            });
            std::panic::set_hook(Box::new(|_| {}));
            let hist = Some(lorcana::replay::check::load_history(std::path::Path::new(arg(&args, "--history").unwrap_or(dir))));
            let (ps, files, bad) = data::replay_dir(std::path::Path::new(dir), hist.as_ref(), shard);
            data::write(out, &ps).unwrap();
            println!("{} positions from {files} replays ({bad} unreadable) -> {out}", ps.len());
        }
        Some("train") => {
            let ps = load(&args);
            let tr: Vec<&Pos> = ps.iter().filter(|p| data::split(p.gid) == 0).collect();
            let va: Vec<&Pos> = ps.iter().filter(|p| data::split(p.gid) == 1).collect();
            let te: Vec<&Pos> = ps.iter().filter(|p| data::split(p.gid) == 2).collect();
            let o = TrainOpts {
                epochs: arg(&args, "--epochs").map_or(8, |x| x.parse().unwrap()),
                lr: arg(&args, "--lr").map_or(0.01, |x| x.parse().unwrap()),
                l2_card: arg(&args, "--l2").map_or(1e-3, |x| x.parse().unwrap()),
                batch: arg(&args, "--batch").map_or(256, |x| x.parse().unwrap()),
                cards: !args.iter().any(|a| a == "--no-cards"),
                hidden: arg(&args, "--hidden").map_or(0, |x| x.parse().unwrap()),
            };
            println!("train {} validation {} test {} positions", tr.len(), va.len(), te.len());
            let mut m = data::train(&tr, &va, &o, &mut |s| println!("{s}"));
            let u = data::score_with(&te, &|_| 0.0);
            let s = data::score_with(&te, &|r| data::score_row(&m, r));
            println!("test uniform: log loss {:.5} top-k {:.4} hand ll {:.3}", u.log_loss, u.topk, u.hand_ll);
            println!("test model:   log loss {:.5} top-k {:.4} hand ll {:.3}", s.log_loss, s.topk, s.hand_ll);
            m.info = serde_json::json!({
                "data": files(&args), "positions": {"train": tr.len(), "validation": va.len(), "test": te.len()},
                "epochs": o.epochs, "hidden": o.hidden, "lr": o.lr, "l2_card": o.l2_card, "cards": o.cards,
                "test": {"uniform": u, "model": s},
            });
            let out = arg(&args, "--out").expect("--out");
            std::fs::write(out, serde_json::to_string(&m).unwrap()).unwrap();
            let mut ws: Vec<(f32, &str)> = m.w.iter().zip(lorcana::guess::DENSE.iter()).map(|(a, b)| (*a, *b)).collect();
            ws.sort_by(|a, b| b.0.abs().partial_cmp(&a.0.abs()).unwrap());
            for (w, n) in ws.iter().take(16) {
                println!("  {n:24} {w:+.3}");
            }
        }
        Some("score") => {
            let ps = load(&args);
            let te: Vec<&Pos> = ps.iter().filter(|p| data::split(p.gid) == 2).collect();
            let m = match arg(&args, "--model") {
                Some(f) => HandModel::load(f).unwrap(),
                None => lorcana::guess::model().clone(),
            };
            let u = data::score_with(&te, &|_| 0.0);
            let s = data::score_with(&te, &|r| data::score_row(&m, r));
            println!("{} test positions", te.len());
            println!("uniform: log loss {:.5} top-k {:.4} hand ll {:.3}", u.log_loss, u.topk, u.hand_ll);
            println!("model:   log loss {:.5} top-k {:.4} hand ll {:.3}", s.log_loss, s.topk, s.hand_ll);
            // by game stage
            for (lo, hi) in [(0u16, 6u16), (6, 12), (12, 99)] {
                let sub: Vec<&Pos> = te.iter().copied().filter(|p| p.turn >= lo && p.turn < hi).collect();
                let u = data::score_with(&sub, &|_| 0.0);
                let s = data::score_with(&sub, &|r| data::score_row(&m, r));
                println!("  turns {lo}-{hi}: {} pos, log loss {:.4} -> {:.4}, top-k {:.3} -> {:.3}", sub.len(), u.log_loss, s.log_loss, u.topk, s.topk);
            }
        }
        _ => eprintln!("usage: handguess selfplay|replays|train|score (see the file header)"),
    }
}
