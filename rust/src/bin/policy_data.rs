//! Training positions for the v5 policy model from every duels.ink replay under a folder (see learn::data).
//!
//!     policy_data data/replays --out data/policy [--shard K/N] [--threads 8] [--limit 100]
//!
//! Writes DIR/shard-K-of-N.bin.gz with the positions of every N-th replay (sorted by path) starting at K, so a
//! long extraction can run as several short jobs. Prints a one-line summary.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Mutex;
use std::time::Instant;

use lorcana::learn::data::{extract_file, write_shard, RawPos, F_PARTIAL};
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
