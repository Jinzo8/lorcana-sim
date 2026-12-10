//! Read every duels.ink replay under a folder and check each move in the sim (tools/human_games.py's replay
//! half). By default writes one JSON line per replay: {"file", "path", "rec", "decisions"} (as
//! parity/py_replays.py, plus the path; tools/human_games.py reads these through lorcana/rust.py). With --out DIR it writes DIR/games.jsonl and DIR/decisions.jsonl instead, like
//! tools/human_games.py (replays only: no live logs, no report.md).
//!
//!     cargo run --release --bin replays -- data/replays [--no-sim] > rust.jsonl
//!     cargo run --release --bin replays -- data/replays --out data/human-rs [--queue S14]

use std::io::Write;
use std::path::Path;
use std::time::Instant;

use lorcana::replay::check::{apply_history, build_replay_game, history_for, load_history, walk};
use serde::Serialize;
use serde_json::{json, Value};

#[derive(Serialize)]
struct Line<'a> {
    file: &'a str,
    path: &'a str,
    rec: &'a Value,
    decisions: &'a [Value],
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let folder = args.iter().find(|a| !a.starts_with("--")).cloned().unwrap_or_else(|| "data/replays".into());
    let sim = !args.iter().any(|a| a == "--no-sim");
    let opt = |name: &str| args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).cloned();
    let out_dir = opt("--out");
    let queue = opt("--queue");
    let queue_ok = |q: Option<&Value>| match &queue {
        None => true,
        Some(prefix) => q
            .and_then(|v| v.as_str())
            .map_or(false, |s| s.to_uppercase().starts_with(&prefix.to_uppercase())),
    };
    let folder = args
        .iter()
        .enumerate()
        .find(|(i, a)| !a.starts_with("--") && (*i == 0 || !["--out", "--queue"].contains(&args[i - 1].as_str())))
        .map(|(_, a)| a.clone())
        .unwrap_or(folder);
    let mut games: Vec<Value> = Vec::new();
    let mut all_decisions: Vec<Value> = Vec::new();
    let mut skipped_queue = 0;
    let history = load_history(Path::new(&folder));
    let mut paths: Vec<String> = Vec::new();
    walk(Path::new(&folder), &mut |p| {
        let s = p.to_string_lossy().to_string();
        if s.ends_with(".replay.gz") {
            paths.push(s);
        }
    });
    paths.sort();
    let t0 = Instant::now();
    let out = std::io::stdout();
    let mut out = std::io::BufWriter::new(out.lock());
    let (mut n, mut moves) = (0, 0);
    for path in paths.iter() {
        let name = Path::new(path).file_name().unwrap().to_string_lossy().to_string();
        let two = name
            .strip_suffix(".replay.gz")
            .and_then(|s| s.rsplit_once("_p"))
            .map_or(true, |(_, d)| !(d.len() == 1 && ('3'..='9').contains(&d.chars().next().unwrap())));
        if !two {
            continue;
        }
        let h = history_for(&history, &name);
        if queue.is_some() && !queue_ok(h.map(lorcana::replay::check::history_queue).as_ref()) {
            skipped_queue += 1;
            continue;
        }
        match build_replay_game(Path::new(path), sim) {
            Ok((mut rec, ds)) => {
                if let Some(h) = h {
                    apply_history(&mut rec, h);
                }
                n += 1;
                moves += ds.len();
                if out_dir.is_some() {
                    // a later replay of the same game (the other player's view) replaces the earlier one
                    let gid = rec["game_id"].clone();
                    if games.iter().any(|g| g["game_id"] == gid) {
                        games.retain(|g| g["game_id"] != gid);
                        all_decisions.retain(|d| d["game_id"] != gid);
                    }
                    games.push(rec);
                    all_decisions.extend(ds);
                    continue;
                }
                serde_json::to_writer(&mut out, &Line { file: &name, path, rec: &rec, decisions: &ds }).unwrap();
                out.write_all(b"\n").unwrap();
            }
            Err(e) => writeln!(out, "{}", json!({"file": name, "path": path, "error": e})).unwrap(),
        }
    }
    if skipped_queue > 0 {
        eprintln!("replays skipped: {skipped_queue} other or unknown format");
    }
    if let Some(dir) = out_dir {
        if queue.is_some() {
            let keep: Vec<Value> =
                games.iter().filter(|g| queue_ok(g.get("queue"))).map(|g| g["game_id"].clone()).collect();
            games.retain(|g| keep.contains(&g["game_id"]));
            all_decisions.retain(|d| keep.contains(&d["game_id"]));
        }
        std::fs::create_dir_all(&dir).expect("create --out folder");
        let write = |name: &str, rows: &[Value]| {
            let f = std::fs::File::create(Path::new(&dir).join(name)).expect("write");
            let mut w = std::io::BufWriter::new(f);
            for r in rows {
                serde_json::to_writer(&mut w, r).unwrap();
                w.write_all(b"\n").unwrap();
            }
        };
        write("games.jsonl", &games);
        write("decisions.jsonl", &all_decisions);
        eprintln!("wrote {} games, {} decisions to {dir}", games.len(), all_decisions.len());
    }
    eprintln!("{n} replays, {moves} moves in {:.1}s", t0.elapsed().as_secs_f64());
}
