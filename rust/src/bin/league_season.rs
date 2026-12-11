//! One season of a bot league: a double round robin, then best-of-7 playoffs for the top 8.
//!
//!   league_season --entries ../results/league16/entries.json --seed 1 --out ../results/league16/season-1
//!                 [--threads N] [--playoff 8] [--best-of 7] [--legs 2]
//!
//! --legs 1: a single round robin (each pair once, the side going first alternating by entry index parity), a strict
//! subset of the double round robin's games. --legs 0: no regular season; the bracket is seeded by entry order (a
//! straight knockout tournament, e.g. --legs 0 --playoff 16 --best-of 3).
//!
//! --double: the playoff bracket is double elimination instead (opt-in). Winners bracket as above; a first series
//! loss drops an entry into the losers bracket, a second loss ends its run. Losers-bracket drop-ins are crossed
//! (reverse order) so first-round rematches are avoided. The winners-bracket champion meets the losers-bracket
//! champion in the grand final; if the losers-bracket side wins it, a second (reset) final decides the title.
//! The higher original seed goes first in game 1 of every series, except that in the first round an entry with
//! "r1_first": true in the entries file goes first in game 1 against an unmarked one.
//!
//! Entries: a JSON list of {"name", "bot" (roster name, any search switch), "deck" (a deck name, an "ids:" list, or
//! a key of decks.json next to the entries file)}.
//!
//! Regular season: every pair plays twice on the pair's own seed, each side going first once (entry order decides
//! the seat; the seat does not matter beyond who goes first). A win is 1 point, a draw (turn limit) half each.
//! Standings: points, then points in the games among the tied entries, then lore difference, then entry order.
//!
//! Playoffs: the top `--playoff` (8) seeded 1v8, 4v5, 2v7, 3v6, winners meet in the bracket (no reseeding), each
//! series best of `--best-of` (7). The higher seed goes first in game 1, then the loser of each game goes first in
//! the next (Lorcana's rule). A drawn game does not count and is replayed on the next seed, at most 3 times a
//! series. The series of a round run in parallel.
//!
//! Seeds: regular-season game = seed * 1_000_000 + pair * 2 + leg; playoff game = seed * 1_000_000 + 500_000 +
//! round * 10_000 + series * 100 + game. A season is fixed by (entries, seed, code).
//!
//! Output (--out DIR): games.jsonl (one line per game, appended as it finishes) and standings.md. Rerunning with the
//! same DIR resumes: games already in games.jsonl are not replayed, so a run can be stopped and restarted.

use std::collections::HashMap;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::Game;
use serde_json::{json, Value};

#[derive(Clone)]
struct Entry {
    name: String,
    bot: String,
    deck_label: String,
    deck: Vec<u16>,
    /// "r1_first": true in the entries file: goes first in game 1 of its first-round series (--double brackets)
    r1_first: bool,
}

#[derive(Clone, Debug)]
struct Rec {
    stage: String,
    a: usize,
    b: usize,
    /// game index within the pair (regular season: leg 0/1) or series
    g: u64,
    seed: u64,
    a_first: bool,
    /// a's score
    w: f64,
    lore: [i32; 2],
    turns: i32,
}

impl Rec {
    fn key(&self) -> (String, usize, usize, u64) {
        (self.stage.clone(), self.a, self.b, self.g)
    }
}

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

fn load_entries(path: &Path) -> Vec<Entry> {
    let v: Value = serde_json::from_str(&std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{}: {e}", path.display())))
        .expect("entries json");
    let decks: Value = std::fs::read_to_string(path.with_file_name("decks.json"))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or(Value::Null);
    v.as_array()
        .expect("entries: a list")
        .iter()
        .map(|e| {
            let name = e["name"].as_str().expect("name").to_string();
            let bot = e["bot"].as_str().expect("bot").to_string();
            roster::resolve(&bot).unwrap_or_else(|err| panic!("{name}: {err}"));
            let label = e["deck"].as_str().expect("deck").to_string();
            let spec = decks[&label]["ids"].as_str().map(String::from).unwrap_or_else(|| label.clone());
            let d = deck(&spec).unwrap_or_else(|| panic!("{name}: no deck {label}"));
            assert!(d.len() == 60, "{name}: deck {label} has {} cards", d.len());
            let r1_first = e["r1_first"].as_bool().unwrap_or(false);
            Entry { name, bot, deck_label: label, deck: d, r1_first }
        })
        .collect()
}

/// Plays one game: entry a in seat 0, b in seat 1.
fn play(es: &[Entry], a: usize, b: usize, seed: u64, a_first: bool) -> (f64, [i32; 2], i32) {
    let pa = roster::build(&es[a].bot, seed * 13 + 1).unwrap();
    let pb = roster::build(&es[b].bot, seed * 13 + 2).unwrap();
    let mut g = Game::new([&es[a].deck, &es[b].deck], [pa, pb], seed, Some(if a_first { 0 } else { 1 }));
    let w = match g.play_game() {
        Some(0) => 1.0,
        Some(_) => 0.0,
        None => 0.5,
    };
    (w, [g.pl(0).lore, g.pl(1).lore], g.turn)
}

struct Log {
    file: Mutex<std::fs::File>,
    recs: Mutex<Vec<Rec>>,
}

impl Log {
    fn push(&self, es: &[Entry], r: Rec) {
        let line = json!({"stage": r.stage, "a": es[r.a].name, "b": es[r.b].name, "g": r.g, "seed": r.seed,
            "a_first": r.a_first, "w": r.w, "lore": r.lore, "turns": r.turns,
            "deck_a": es[r.a].deck_label, "deck_b": es[r.b].deck_label});
        writeln!(self.file.lock().unwrap(), "{line}").unwrap();
        self.recs.lock().unwrap().push(r);
    }
    fn find(&self, stage: &str, a: usize, b: usize, g: u64) -> Option<Rec> {
        self.recs.lock().unwrap().iter().find(|r| r.stage == stage && r.a == a && r.b == b && r.g == g).cloned()
    }
}

fn load_log(path: &Path, es: &[Entry]) -> Vec<Rec> {
    let idx: HashMap<&str, usize> = es.iter().enumerate().map(|(i, e)| (e.name.as_str(), i)).collect();
    let mut out: Vec<Rec> = Vec::new();
    for line in std::fs::read_to_string(path).unwrap_or_default().lines().filter(|l| !l.trim().is_empty()) {
        let v: Value = serde_json::from_str(line).expect("games.jsonl line");
        let r = Rec {
            stage: v["stage"].as_str().unwrap().into(),
            a: idx[v["a"].as_str().unwrap()],
            b: idx[v["b"].as_str().unwrap()],
            g: v["g"].as_u64().unwrap(),
            seed: v["seed"].as_u64().unwrap(),
            a_first: v["a_first"].as_bool().unwrap(),
            w: v["w"].as_f64().unwrap(),
            lore: [v["lore"][0].as_i64().unwrap() as i32, v["lore"][1].as_i64().unwrap() as i32],
            turns: v["turns"].as_i64().unwrap_or(0) as i32,
        };
        if !out.iter().any(|x| x.key() == r.key()) {
            out.push(r);
        }
    }
    out
}

/// Standings over the regular-season games: (entry, points, games, lore difference), best first.
fn standings(es: &[Entry], recs: &[Rec]) -> Vec<(usize, f64, usize, i32)> {
    let reg: Vec<&Rec> = recs.iter().filter(|r| r.stage == "regular").collect();
    let mut pts = vec![0.0; es.len()];
    let mut gp = vec![0usize; es.len()];
    let mut lore = vec![0i32; es.len()];
    for r in &reg {
        pts[r.a] += r.w;
        pts[r.b] += 1.0 - r.w;
        gp[r.a] += 1;
        gp[r.b] += 1;
        lore[r.a] += r.lore[0] - r.lore[1];
        lore[r.b] += r.lore[1] - r.lore[0];
    }
    // head to head among the entries tied on points
    let h2h = |i: usize| -> f64 {
        reg.iter()
            .filter(|r| pts[r.a] == pts[i] && pts[r.b] == pts[i])
            .map(|r| if r.a == i { r.w } else if r.b == i { 1.0 - r.w } else { 0.0 })
            .sum()
    };
    let mut order: Vec<usize> = (0..es.len()).collect();
    order.sort_by(|&x, &y| {
        pts[y]
            .partial_cmp(&pts[x])
            .unwrap()
            .then(h2h(y).partial_cmp(&h2h(x)).unwrap())
            .then(lore[y].cmp(&lore[x]))
            .then(x.cmp(&y))
    });
    order.into_iter().map(|i| (i, pts[i], gp[i], lore[i])).collect()
}

/// A best-of series between seeds hi and lo (entry indexes); hi goes first in game 1, then the loser goes first.
/// Returns (winner, wins of hi, wins of lo).
fn series(es: &[Entry], log: &Log, stage: &str, hi: usize, lo: usize, base_seed: u64, best_of: u32) -> (usize, u32, u32) {
    series_from(es, log, stage, hi, lo, base_seed, best_of, true)
}

/// As `series`, with who goes first in game 1 given (hi_first_g1).
#[allow(clippy::too_many_arguments)]
fn series_from(es: &[Entry], log: &Log, stage: &str, hi: usize, lo: usize, base_seed: u64, best_of: u32, hi_first_g1: bool) -> (usize, u32, u32) {
    let need = best_of / 2 + 1;
    let (mut whi, mut wlo, mut draws) = (0u32, 0u32, 0u32);
    let mut hi_first = hi_first_g1;
    let mut g = 0u64;
    while whi < need && wlo < need {
        let seed = base_seed + g;
        let r = match log.find(stage, hi, lo, g) {
            Some(r) => r,
            None => {
                let (w, lore, turns) = play(es, hi, lo, seed, hi_first);
                let r = Rec { stage: stage.into(), a: hi, b: lo, g, seed, a_first: hi_first, w, lore, turns };
                log.push(es, r.clone());
                r
            }
        };
        if r.w == 1.0 {
            whi += 1;
            hi_first = false;
        } else if r.w == 0.0 {
            wlo += 1;
            hi_first = true;
        } else {
            draws += 1;
            if draws > 3 {
                // still level after 3 replays: the higher seed takes the game
                whi += 1;
            }
        }
        g += 1;
    }
    (if whi >= need { hi } else { lo }, whi, wlo)
}

/// Plays one round of series in parallel. Each match: (stage, round id, index, x, y) with x, y = (seed, entry).
/// Returns (hi, lo, winner entry, hi wins, lo wins) per match, hi = the better (lower) seed.
#[allow(clippy::type_complexity)]
fn run_round(
    es: &Arc<Vec<Entry>>,
    log: &Arc<Log>,
    seed: u64,
    best_of: u32,
    matches: Vec<(String, u64, usize, (usize, usize), (usize, usize))>,
) -> Vec<((usize, usize), (usize, usize), usize, u32, u32)> {
    let hs: Vec<_> = matches
        .into_iter()
        .map(|(stage, round, k, x, y)| {
            let (hi, lo) = if x.0 < y.0 { (x, y) } else { (y, x) };
            let (es, log) = (es.clone(), log.clone());
            let base = seed * 1_000_000 + 500_000 + round * 10_000 + k as u64 * 100;
            // first round: an entry marked r1_first goes first in game 1 (if only one side is marked)
            let hi_first = !(stage == "wb1" && es[lo.1].r1_first && !es[hi.1].r1_first);
            std::thread::spawn(move || {
                let (w, a, b) = series_from(&es, &log, &stage, hi.1, lo.1, base, best_of, hi_first);
                eprintln!("  {stage}: ({}) {} {a}-{b} ({}) {}", hi.0, es[hi.1].name, lo.0, es[lo.1].name);
                (hi, lo, w, a, b)
            })
        })
        .collect();
    hs.into_iter().map(|h| h.join().unwrap()).collect()
}

/// Double-elimination bracket over `first` (bracket order, (seed, entry) pairs). Returns the champion's entry.
/// Rounds are run in phases so the winners and losers brackets share the cores: [W1] [W2 L1] [W3 L2] ... .
#[allow(clippy::type_complexity)]
fn double_elim(
    es: &Arc<Vec<Entry>>,
    log: &Arc<Log>,
    first: Vec<(usize, usize)>,
    seed: u64,
    best_of: u32,
    rounds: &mut Vec<Vec<(usize, usize, usize, u32, u32)>>,
    names: &mut Vec<String>,
) -> usize {
    type S = (usize, usize);
    type R = ((usize, usize), (usize, usize), usize, u32, u32);
    let split = |r: &R| -> (S, S) { if r.2 == r.0 .1 { (r.0, r.1) } else { (r.1, r.0) } };
    let mut record = |res: &[R], name: String, rounds: &mut Vec<Vec<(usize, usize, usize, u32, u32)>>| {
        rounds.push(res.iter().map(|r| (r.0 .1, r.1 .1, r.2, r.3, r.4)).collect());
        names.push(name);
    };
    let mut wb: Vec<S> = first; // alive in the winners bracket, bracket order
    let mut lb: Vec<S> = Vec::new(); // alive in the losers bracket
    let mut queue: std::collections::VecDeque<Vec<S>> = Default::default(); // winners-round losers waiting to drop in
    let (mut wr, mut lr) = (0u64, 0u64);
    let wb_name = |n: usize| -> String {
        match n {
            2 => "Winners final".into(),
            4 => "Winners semifinals".into(),
            8 => "Winners quarterfinals".into(),
            n => format!("Winners round of {n}"),
        }
    };
    loop {
        let mut matches = Vec::new();
        let wb_go = wb.len() > 1;
        if wb_go {
            for (k, c) in wb.chunks(2).enumerate() {
                matches.push((format!("wb{}", wr + 1), wr, k, c[0], c[1]));
            }
        }
        // losers round: the first (pairs of winners-round-1 losers), a drop-in round when the survivors match the
        // next drop-ins in number (crossed, so early rematches are avoided), else survivors pair up
        let lb_pairs: Vec<(S, S)> = if lr == 0 {
            queue.pop_front().map(|d| d.chunks(2).map(|c| (c[0], c[1])).collect()).unwrap_or_default()
        } else if queue.front().is_some_and(|d| d.len() == lb.len()) {
            let d = queue.pop_front().unwrap();
            let n = d.len();
            lb.iter().enumerate().map(|(k, &s)| (s, d[n - 1 - k])).collect()
        } else if lb.len() > 1 {
            lb.chunks(2).map(|c| (c[0], c[1])).collect()
        } else {
            vec![]
        };
        let n_w = matches.len();
        let last_lb = !wb_go && queue.is_empty() && lb_pairs.len() == 1;
        for (k, &(x, y)) in lb_pairs.iter().enumerate() {
            matches.push((format!("lb{}", lr + 1), 100 + lr, k, x, y));
        }
        if matches.is_empty() {
            break;
        }
        let res = run_round(es, log, seed, best_of, matches);
        let (wres, lres) = res.split_at(n_w);
        if !lres.is_empty() {
            record(lres, if last_lb { "Losers final".into() } else { format!("Losers round {}", lr + 1) }, rounds);
            lb = lres.iter().map(|r| split(r).0).collect();
            lr += 1;
        }
        if wb_go {
            record(wres, wb_name(wb.len()), rounds);
            wb = wres.iter().map(|r| split(r).0).collect();
            queue.push_back(wres.iter().map(|r| split(r).1).collect());
            wr += 1;
        }
    }
    assert!(wb.len() == 1 && lb.len() == 1 && queue.is_empty(), "bracket did not resolve");
    // grand final: winners champion vs losers champion; a losers-side win forces a reset
    let (w, l) = (wb[0], lb[0]);
    let gf = run_round(es, log, seed, best_of, vec![("grand-final".into(), 200, 0, w, l)]);
    record(&gf, "Grand final".into(), rounds);
    if gf[0].2 == w.1 {
        return w.1;
    }
    let gf2 = run_round(es, log, seed, best_of, vec![("grand-final-reset".into(), 201, 0, w, l)]);
    record(&gf2, "Grand final reset".into(), rounds);
    gf2[0].2
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let entries_path = PathBuf::from(arg(&args, "--entries").unwrap_or("../results/league16/entries.json"));
    let seed: u64 = arg(&args, "--seed").map_or(1, |x| x.parse().unwrap());
    let out = PathBuf::from(arg(&args, "--out").map(String::from).unwrap_or_else(|| format!("../results/league16/season-{seed}")));
    let threads: usize =
        arg(&args, "--threads").map(|x| x.parse().unwrap()).unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()));
    let n_playoff: usize = arg(&args, "--playoff").map_or(8, |x| x.parse().unwrap());
    let best_of: u32 = arg(&args, "--best-of").map_or(7, |x| x.parse().unwrap());
    assert!(n_playoff.is_power_of_two(), "--playoff must be a power of two");
    let es = Arc::new(load_entries(&entries_path));
    assert!(es.len() >= n_playoff, "fewer entries than playoff spots");
    std::fs::create_dir_all(&out).unwrap();
    let gpath = out.join("games.jsonl");
    // --legs 1: a single round robin, each pair playing only the leg where (i + j) is even -> i first, odd -> j
    // first (so going first is balanced); those games are the same as in the double round robin. Games of the
    // other leg already on file are ignored.
    let legs: u64 = arg(&args, "--legs").map_or(2, |x| x.parse().unwrap());
    assert!(legs <= 2, "--legs must be 0, 1 or 2");
    let one_leg = |i: usize, j: usize| ((i + j) % 2) as u64;
    let mut have = load_log(&gpath, &es);
    if legs == 1 {
        have.retain(|r| r.stage != "regular" || r.g == one_leg(r.a, r.b));
    }
    let file = std::fs::OpenOptions::new().create(true).append(true).open(&gpath).unwrap();
    let log = Arc::new(Log { file: Mutex::new(file), recs: Mutex::new(have) });
    let t0 = Instant::now();

    // regular season
    let mut jobs = Vec::new();
    let mut pair = 0u64;
    for i in 0..es.len() {
        for j in i + 1..es.len() {
            for leg in 0..2u64 {
                if legs == 0 || (legs == 1 && leg != one_leg(i, j)) {
                    continue;
                }
                if log.find("regular", i, j, leg).is_none() {
                    jobs.push((i, j, leg, seed * 1_000_000 + pair * 2 + leg));
                }
            }
            pair += 1;
        }
    }
    // play in round-robin rounds (circle method), so the standings are even at any point of the season; the order
    // does not change any game, each is fixed by its pair's seed
    let n = es.len() + es.len() % 2;
    let round_of = |i: usize, j: usize| -> usize {
        // circle method: entry n-1 fixed; round r pairs (r + k) and (r - k) mod (n - 1), and r with n-1
        let m = n - 1;
        if j == n - 1 || i == n - 1 { if i == n - 1 { j % m } else { i % m } } else { (i + j) * (m + 1) / 2 % m }
    };
    jobs.sort_by_key(|&(i, j, leg, _)| (leg, round_of(i, j), i, j));
    let total = jobs.len();
    eprintln!("regular season: {total} games to play ({} on file)", log.recs.lock().unwrap().len());
    let jobs = Arc::new(jobs);
    let next = Arc::new(Mutex::new(0usize));
    let done = Arc::new(Mutex::new(0usize));
    let workers: Vec<_> = (0..threads.max(1))
        .map(|_| {
            let (jobs, next, done, es, log) = (jobs.clone(), next.clone(), done.clone(), es.clone(), log.clone());
            std::thread::spawn(move || loop {
                let k = {
                    let mut n = next.lock().unwrap();
                    *n += 1;
                    *n - 1
                };
                let Some(&(i, j, leg, s)) = jobs.get(k) else { break };
                // the pair's own seed for both legs, so each side sees the same shuffles going first and second
                let s = s - leg;
                let (w, lore, turns) = play(&es, i, j, s, leg == 0);
                log.push(&es, Rec { stage: "regular".into(), a: i, b: j, g: leg, seed: s, a_first: leg == 0, w, lore, turns });
                let mut d = done.lock().unwrap();
                *d += 1;
                if *d % 20 == 0 || *d == total {
                    eprintln!("  {}/{total} ({:.0}s)", *d, t0.elapsed().as_secs_f64());
                }
            })
        })
        .collect();
    for w in workers {
        w.join().unwrap();
    }
    let recs = log.recs.lock().unwrap().clone();
    let table = standings(&es, &recs);

    // playoffs: bracket order 1v8, 4v5, 2v7, 3v6 (for 8; the standard order for any power of two)
    fn bracket(n: usize) -> Vec<usize> {
        let mut b = vec![1usize];
        while b.len() < n {
            let m = b.len() * 2 + 1;
            b = b.iter().flat_map(|&s| [s, m - s]).collect();
        }
        b
    }
    let seeds: Vec<usize> = table.iter().take(n_playoff).map(|t| t.0).collect();
    let mut alive: Vec<(usize, usize)> = bracket(n_playoff).into_iter().map(|s| (s, seeds[s - 1])).collect();
    let double = args.iter().any(|a| a == "--double");
    let mut rounds: Vec<Vec<(usize, usize, usize, u32, u32)>> = Vec::new(); // (hi entry, lo entry, winner, hi wins, lo wins)
    let mut round_names: Vec<String> = Vec::new();
    let champion;
    if double {
        assert!(n_playoff >= 4, "--double needs at least 4 playoff spots");
        champion = double_elim(&es, &log, alive, seed, best_of, &mut rounds, &mut round_names);
    } else {
        let mut round = 0u64;
        while alive.len() > 1 {
            let stage = match alive.len() {
                2 => "final".to_string(),
                4 => "semifinal".to_string(),
                8 => "quarterfinal".to_string(),
                n => format!("round-of-{n}"),
            };
            eprintln!("{stage}");
            let matches: Vec<((usize, usize), (usize, usize))> = alive.chunks(2).map(|c| (c[0], c[1])).collect();
            let hs: Vec<_> = matches
                .iter()
                .enumerate()
                .map(|(k, &(x, y))| {
                    let (hi, lo) = if x.0 < y.0 { (x, y) } else { (y, x) };
                    let (es, log, stage) = (es.clone(), log.clone(), stage.clone());
                    let base = seed * 1_000_000 + 500_000 + round * 10_000 + k as u64 * 100;
                    std::thread::spawn(move || {
                        let (w, a, b) = series(&es, &log, &stage, hi.1, lo.1, base, best_of);
                        (hi, lo, w, a, b)
                    })
                })
                .collect();
            let res: Vec<_> = hs.into_iter().map(|h| h.join().unwrap()).collect();
            for (hi, lo, w, a, b) in &res {
                eprintln!("  ({}) {} {a}-{b} ({}) {}", hi.0, es[hi.1].name, lo.0, es[lo.1].name);
                let _ = w;
            }
            rounds.push(res.iter().map(|&(hi, lo, w, a, b)| (hi.1, lo.1, w, a, b)).collect());
            round_names.push(match res.len() { 1 => "Final", 2 => "Semifinals", 4 => "Quarterfinals", 8 => "Round of 16", _ => "Round" }.to_string());
            alive = res.iter().map(|&(hi, lo, w, _, _)| if w == hi.1 { hi } else { lo }).collect();
            round += 1;
        }
        champion = alive[0].1;
    }

    // report
    let recs = log.recs.lock().unwrap().clone();
    let seed_of: HashMap<usize, usize> = seeds.iter().enumerate().map(|(k, &e)| (e, k + 1)).collect();
    let mut md = String::new();
    md += &format!("# League season {seed}\n\nEntries `{}`, seed {seed}, {} games, {:.0} s.\n\n", entries_path.display(), recs.len(), t0.elapsed().as_secs_f64());
    md += &format!("**Champion: {} ({}, {})**\n\n", es[champion].name, es[champion].bot, es[champion].deck_label);
    if legs > 0 {
    md += "## Regular season\n\n| # | entry | bot | deck | W-L-D | points | lore diff |\n|---|---|---|---|---|---|---|\n";
    for (k, &(i, p, g, l)) in table.iter().enumerate() {
        let w = recs.iter().filter(|r| r.stage == "regular" && ((r.a == i && r.w == 1.0) || (r.b == i && r.w == 0.0))).count();
        let d = recs.iter().filter(|r| r.stage == "regular" && (r.a == i || r.b == i) && r.w == 0.5).count();
        md += &format!(
            "| {} | **{}** | `{}` | {} | {}-{}-{} | {} | {:+} |\n",
            k + 1,
            es[i].name,
            es[i].bot,
            es[i].deck_label,
            w,
            g - w - d,
            d,
            p,
            l
        );
    }
    } else {
        md += "## Seeds\n\n| seed | entry | bot | deck |\n|---|---|---|---|\n";
        for (k, &(i, ..)) in table.iter().enumerate() {
            md += &format!("| {} | **{}** | `{}` | {} |\n", k + 1, es[i].name, es[i].bot, es[i].deck_label);
        }
    }
    md += &format!("\n## Playoffs (best of {best_of})\n\n");
    if double {
        md += "Double elimination: a second series loss ends an entry's run.\n\n";
    }
    for (res, stage) in rounds.iter().zip(&round_names) {
        md += &format!("**{stage}**\n\n");
        for &(hi, lo, w, a, b) in res {
            let (wn, ln, ws, ls) = if w == hi { (hi, lo, a, b) } else { (lo, hi, b, a) };
            md += &format!("- ({}) {} beat ({}) {}, {ws}-{ls}\n", seed_of[&wn], es[wn].name, seed_of[&ln], es[ln].name);
        }
        md += "\n";
    }
    // deck and going-first summary
    let reg: Vec<&Rec> = recs.iter().filter(|r| r.stage == "regular").collect();
    let first_wins = reg.iter().filter(|r| (r.a_first && r.w == 1.0) || (!r.a_first && r.w == 0.0)).count();
    if !reg.is_empty() {
        md += &format!("Going first won {first_wins} of {} regular-season games.\n", reg.len());
    } else {
        let fw = recs.iter().filter(|r| (r.a_first && r.w == 1.0) || (!r.a_first && r.w == 0.0)).count();
        md += &format!("Going first won {fw} of {} games.\n", recs.len());
    }
    std::fs::write(out.join("standings.md"), &md).unwrap();
    println!("{md}");
}
