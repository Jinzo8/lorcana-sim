//! Training positions for the v5 policy model from every duels.ink replay under a folder (see learn::data).
//!
//!     policy_data data/replays --out data/policy [--shard K/N] [--threads 8] [--limit 100]
//!
//!     policy_data --decisions data/human-live/decisions.jsonl --out data/policy [--test-after UNIX] [--threads 4]
//!
//! The second form reads the overlay's live logs as tools/human_games.py imports them (decisions.jsonl and the
//! games.jsonl beside it; `human_games.py --replays <empty folder>` imports the live logs only) and writes
//! DIR/live.bin.gz, flagged F_LIVE. Spectated games have both hands hidden, so their positions are the rebuilt-hand
//! kind. `--test-after T` holds out every game played at or after unix time T (a time split: "does the model
//! predict the newest games"), whatever its md5 split. Games marked exclude_from_training are left out.
//!
//! Writes DIR/shard-K-of-N.bin.gz with the positions of every N-th replay (sorted by path) starting at K, so a
//! long extraction can run as several short jobs. Prints a one-line summary.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Mutex;
use std::time::Instant;

use lorcana::learn::data::{extract_decisions, extract_file, hash64, split_of, write_shard, RawPos, F_LIVE, F_PARTIAL};
use lorcana::replay::check::{history_for, load_history, walk};

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let opt = |name: &str| args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).cloned();
    let folder = args
        .iter()
        .enumerate()
        .find(|(i, a)| !a.starts_with("--") && (*i == 0 || !args[i - 1].starts_with("--")))
        .map(|(_, a)| a.clone())
        .unwrap_or_else(|| "data/replays".into());
    let out = PathBuf::from(opt("--out").unwrap_or_else(|| "data/policy".into()));
    let (k, n) = opt("--shard")
        .map(|s| {
            let (a, b) = s.split_once('/').expect("--shard K/N");
            (a.parse::<usize>().unwrap(), b.parse::<usize>().unwrap())
        })
        .unwrap_or((0, 1));
    let threads: usize = opt("--threads").map_or_else(
        || std::thread::available_parallelism().map_or(4, |x| x.get()),
        |s| s.parse().unwrap(),
    );
    let limit: usize = opt("--limit").map_or(usize::MAX, |s| s.parse().unwrap());
    // --progress FILE: one line per replay started / finished, to find a replay that hangs
    let progress = opt("--progress").map(|p| Mutex::new(std::fs::OpenOptions::new().create(true).append(true).open(p).expect("--progress")));
    // --skip FILE: replay file names (one per line) to leave out
    let skip: Vec<String> = opt("--skip").map_or(vec![], |p| std::fs::read_to_string(p).unwrap_or_default().lines().map(|l| l.trim().to_string()).filter(|l| !l.is_empty()).collect());
    let log = |s: String| {
        if let Some(f) = &progress {
            use std::io::Write;
            let mut f = f.lock().unwrap();
            let _ = writeln!(f, "{s}");
            let _ = f.flush();
        }
    };
    std::panic::set_hook(Box::new(|_| {}));
    if let Some(dec) = opt("--decisions") {
        let test_after: Option<f64> = opt("--test-after").map(|s| s.parse().expect("--test-after UNIX"));
        live(Path::new(&dec), opt("--games"), &out, threads, test_after);
        return;
    }
    let history = load_history(Path::new(&folder));
    let mut paths: Vec<PathBuf> = vec![];
    walk(Path::new(&folder), &mut |p| {
        let s = p.to_string_lossy();
        if s.ends_with(".replay.gz") {
            let name = p.file_name().unwrap().to_string_lossy().to_string();
            // _p3.._p9 files are other games of a Bo3 seen from a third seat: skip, as bin/replays does
            let two = name
                .strip_suffix(".replay.gz")
                .and_then(|s| s.rsplit_once("_p"))
                .map_or(true, |(_, d)| !(d.len() == 1 && ('3'..='9').contains(&d.chars().next().unwrap())));
            if two && !skip.contains(&name) {
                paths.push(p.to_path_buf());
            }
        }
    });
    paths.sort();
    let mine: Vec<PathBuf> = paths.iter().enumerate().filter(|(i, _)| i % n == k).map(|(_, p)| p.clone()).take(limit).collect();
    let t0 = Instant::now();
    let next = AtomicUsize::new(0);
    let results: Mutex<Vec<(usize, Vec<RawPos>)>> = Mutex::new(vec![]);
    let errors = AtomicUsize::new(0);
    std::thread::scope(|s| {
        for _ in 0..threads {
            s.spawn(|| loop {
                let i = next.fetch_add(1, Ordering::Relaxed);
                if i >= mine.len() {
                    break;
                }
                let p = &mine[i];
                let name = p.file_name().unwrap().to_string_lossy().to_string();
                let h = history_for(&history, &name);
                log(format!("start {i} {name}"));
                let t = Instant::now();
                match std::panic::catch_unwind(|| extract_file(p, h)) {
                    Ok(Ok(v)) => results.lock().unwrap().push((i, v)),
                    _ => {
                        errors.fetch_add(1, Ordering::Relaxed);
                    }
                }
                log(format!("done {i} {name} {:.2}", t.elapsed().as_secs_f64()));
            });
        }
    });
    let mut res = results.into_inner().unwrap();
    res.sort_by_key(|r| r.0);
    let pos: Vec<RawPos> = res.into_iter().flat_map(|r| r.1).collect();
    std::fs::create_dir_all(&out).expect("create --out");
    let path = out.join(format!("shard-{k}-of-{n}.bin.gz"));
    write_shard(&path, &pos);
    let partial = pos.iter().filter(|p| p.flags & F_PARTIAL != 0).count();
    let moves: usize = pos.iter().map(|p| p.moves.len()).sum();
    println!(
        "{}",
        serde_json::json!({
            "shard": format!("{k}/{n}"), "replays": mine.len(), "errors": errors.load(Ordering::Relaxed),
            "positions": pos.len(), "partial": partial, "avg_moves": (moves as f64 / pos.len().max(1) as f64 * 10.0).round() / 10.0,
            "secs": (t0.elapsed().as_secs_f64() * 10.0).round() / 10.0, "out": path.to_string_lossy(),
        })
    );
}

/// policy_data --decisions: the overlay's live logs (tools/human_games.py's decisions.jsonl + games.jsonl)
fn live(dec: &Path, games: Option<String>, out: &Path, threads: usize, test_after: Option<f64>) {
    use serde_json::Value;
    use std::collections::HashMap;
    use std::io::BufRead;
    let t0 = Instant::now();
    let gpath = games.map(PathBuf::from).unwrap_or_else(|| dec.with_file_name("games.jsonl"));
    // game id -> (Set 14?, held out?)
    let mut meta: HashMap<String, (bool, u8)> = HashMap::new();
    let mut excluded = 0;
    for line in std::io::BufReader::new(std::fs::File::open(&gpath).expect("games.jsonl")).lines() {
        let g: Value = serde_json::from_str(&line.unwrap()).unwrap();
        if g["quality"]["exclude_from_training"].as_bool() == Some(true) {
            excluded += 1;
            continue;
        }
        let gid = g["game_id"].as_str().unwrap().to_string();
        let s14 = g["queue"].as_str().map_or(false, |q| q.to_uppercase().starts_with("S14"));
        let newest = match (test_after, g["played_at"].as_f64()) {
            (Some(t), Some(at)) => at >= t,
            _ => false,
        };
        let split = if newest { 2 } else { split_of(&gid) };
        meta.insert(gid, (s14, split));
    }
    let mut by_game: Vec<(String, Vec<Value>)> = vec![];
    for line in std::io::BufReader::new(std::fs::File::open(dec).expect("--decisions")).lines() {
        let d: Value = serde_json::from_str(&line.unwrap()).unwrap();
        let gid = d["game_id"].as_str().unwrap_or("").to_string();
        if !meta.contains_key(&gid) {
            continue;
        }
        match by_game.last_mut() {
            Some((g, v)) if *g == gid => v.push(d),
            _ => by_game.push((gid, vec![d])),
        }
    }
    for (_, v) in by_game.iter_mut() {
        v.sort_by_key(|d| d["i"].as_i64().unwrap_or(0));
    }
    let next = AtomicUsize::new(0);
    let results: Mutex<Vec<(usize, Vec<RawPos>)>> = Mutex::new(vec![]);
    let errors = AtomicUsize::new(0);
    std::thread::scope(|s| {
        for _ in 0..threads {
            s.spawn(|| loop {
                let i = next.fetch_add(1, Ordering::Relaxed);
                if i >= by_game.len() {
                    break;
                }
                let (gid, ds) = &by_game[i];
                let (s14, split) = meta[gid];
                match std::panic::catch_unwind(|| extract_decisions(gid, s14, split, hash64(gid), F_LIVE, ds)) {
                    Ok(v) => results.lock().unwrap().push((i, v)),
                    Err(_) => {
                        errors.fetch_add(1, Ordering::Relaxed);
                    }
                }
            });
        }
    });
    let mut res = results.into_inner().unwrap();
    res.sort_by_key(|r| r.0);
    let pos: Vec<RawPos> = res.into_iter().flat_map(|r| r.1).collect();
    std::fs::create_dir_all(out).expect("create --out");
    let path = out.join("live.bin.gz");
    write_shard(&path, &pos);
    let partial = pos.iter().filter(|p| p.flags & F_PARTIAL != 0).count();
    let held = pos.iter().filter(|p| p.split == 2).count();
    println!(
        "{}",
        serde_json::json!({
            "games": by_game.len(), "excluded": excluded, "errors": errors.load(Ordering::Relaxed), "positions": pos.len(),
            "partial": partial, "held_out": held, "secs": (t0.elapsed().as_secs_f64() * 10.0).round() / 10.0,
            "out": path.to_string_lossy(),
        })
    );
}
