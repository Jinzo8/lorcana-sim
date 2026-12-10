//! The bot rating ladder: every bot version on one scale, kept in results/ladder so versions add up over time.
//!
//!   ladder init                                   the gauntlet bots (ladder.json) play each other
//!   ladder add --name L --bot SPEC [--name L2 --bot SPEC2 ...] [--vs a,b] [--among] [--blocks N] [--note ".."]
//!              [--opp-suffix -nodeep] [--only-decks a,b]
//!                                                 rate new bot versions against the gauntlet
//!   ladder rate                                   refit the ratings and rewrite LADDER.md
//!   ladder compare A B [--by-deck]                the two entries on the games they share, block by block
//!   common: [--dir results/ladder] [--threads N] [--boot 200]
//!
//! An entry is a label plus a roster bot name (bot/roster.rs), so anything the roster can name can be rated:
//! "mooo+search:sims=24", "kriston+search", "mooo+search+cfg:principles=1,race=0.5" (any BotConfig field through
//! "+cfg:", any SearchConfig field through "+search:"). The label is the version: the same bot name plays
//! differently after the code changes, so `add` records the commit and refuses to add games to a label from
//! another commit or with another bot name. Use a new label ("planner-v2") for a new version.
//!
//! Games come in blocks of four, as in search_league: one deck pairing per block (every pair of the gauntlet
//! decks and every mirror, in turn), each bot once with each deck, each seat once going first, all four on the
//! block's seed. Every entry plays the same blocks against the same gauntlet bots, so two entries are compared
//! on the same shuffles (`compare` uses exactly that, and the error bars resample whole blocks).
//!
//! Ratings are Bradley-Terry on the Elo scale (400 points = 10:1 odds), with the anchor bot fixed at 1500, a
//! strength for each deck and one for going first fitted alongside, so a bot's rating is not moved by which
//! decks it happened to hold. The per-archetype columns refit one entry's rating on the games where it piloted
//! (or faced) decks of that archetype, everything else held at the overall fit.
//!
//! Files (results/ladder): ladder.json (decks with archetypes, exclude_decks, gauntlet, anchor, seed, blocks), entries.json,
//! games/<label>.jsonl (one line per game, written by the run that added the label), LADDER.md (generated).

use std::collections::{BTreeMap, HashMap, HashSet};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::Game;
use serde_json::{json, Value};

const SCALE: f64 = 400.0 / std::f64::consts::LN_10;

/// The archetype of each proven deck (cards::PROVEN_DECKS, the default pool of every sim since 2026-12-10).
/// A deck not listed here is "other"; ladder.json can say otherwise.
const ARCHETYPES: [(&str, &str); 11] = [
    ("circle-of-life-worlds", "control"),
    ("emerald-amethyst-red", "control"),
    ("emerald-ruby-portugal", "control"),
    ("emerald-ruby-sky", "control"),
    ("amber-steel-worlds", "aggro"),
    ("princess-aggro-worlds", "aggro"),
    ("emerald-steel-mexico", "aggro"),
    ("detectives-worlds", "midrange"),
    ("amethyst-steel-ccq", "midrange"),
    ("amethyst-ruby-glasgow", "midrange"),
    ("amber-amethyst-glasgow", "midrange"),
];

fn default_config() -> Value {
    let decks: Vec<Value> = lorcana::cards::PROVEN_DECKS
        .iter()
        .map(|d| json!({"name": d, "archetype": ARCHETYPES.iter().find(|a| a.0 == *d).map_or("other", |a| a.1)}))
        .collect();
    json!({
        "anchor": "mooo",
        "anchor_rating": 1500.0,
        // season 2 (proven decks); season 1 (the classic 8 decks) used seed 1
        "seed": 1001,
        // 66 pairings in all (55 pairs + 11 mirrors); the first 33 are the default run, 33-65 the top-up
        "blocks": 33,
        "gauntlet": [
            // the gauntlet stays as it was rated: before the deep principles ("-nodeep"), the Emerald/Ruby combo
            // line ("-noerl") and the stronger cody and matt ("-classic") became defaults
            {"label": "cody", "bot": "cody-classic-noerl-nodeep"},
            {"label": "matt", "bot": "matt-classic-noerl-nodeep"},
            {"label": "mooo", "bot": "mooo-noerl-nodeep"},
            {"label": "mooo+search", "bot": "mooo-noerl+search-nodeep"}
        ],
        "decks": decks
    })
}

#[derive(Clone, Debug)]
struct Rec {
    a: String,
    b: String,
    da: String,
    db: String,
    block: u64,
    k: u8,
    seed: u64,
    a_first: bool,
    /// a's score: 1 win, 0 loss, 0.5 draw
    w: f64,
    turns: i64,
}

impl Rec {
    fn to_json(&self) -> Value {
        json!({"a": self.a, "b": self.b, "da": self.da, "db": self.db, "block": self.block, "k": self.k,
               "seed": self.seed, "a_first": self.a_first, "w": self.w, "turns": self.turns})
    }
    fn from_json(v: &Value) -> Option<Rec> {
        Some(Rec {
            a: v["a"].as_str()?.into(),
            b: v["b"].as_str()?.into(),
            da: v["da"].as_str()?.into(),
            db: v["db"].as_str()?.into(),
            block: v["block"].as_u64()?,
            k: v["k"].as_u64()? as u8,
            seed: v["seed"].as_u64()?,
            a_first: v["a_first"].as_bool()?,
            w: v["w"].as_f64()?,
            turns: v["turns"].as_i64().unwrap_or(0),
        })
    }
    /// the same game whichever side is called `a`
    fn key(&self) -> (String, String, u64, u8, u64) {
        if self.a <= self.b {
            (self.a.clone(), self.b.clone(), self.block, self.k, self.seed)
        } else {
            (self.b.clone(), self.a.clone(), self.block, self.k ^ 1, self.seed)
        }
    }
}

struct Ladder {
    dir: PathBuf,
    cfg: Value,
    /// label -> {bot, commit, added, note}
    entries: BTreeMap<String, Value>,
    games: Vec<Rec>,
}

fn read_json(p: &Path) -> Option<Value> {
    serde_json::from_str(&std::fs::read_to_string(p).ok()?).ok()
}

fn write_json(p: &Path, v: &Value) {
    std::fs::write(p, serde_json::to_string_pretty(v).unwrap() + "\n").unwrap_or_else(|e| panic!("{}: {e}", p.display()));
}

impl Ladder {
    /// `count_all`: keep the games of excluded decks too (to know what is already on file before playing)
    fn load(dir: &Path, count_all: bool) -> Ladder {
        std::fs::create_dir_all(dir.join("games")).unwrap_or_else(|e| panic!("{}: {e}", dir.display()));
        let cfg_path = dir.join("ladder.json");
        let cfg = read_json(&cfg_path).unwrap_or_else(|| {
            let c = default_config();
            write_json(&cfg_path, &c);
            c
        });
        let entries: BTreeMap<String, Value> =
            read_json(&dir.join("entries.json")).and_then(|v| serde_json::from_value(v).ok()).unwrap_or_default();
        let mut games = Vec::new();
        let mut seen = HashSet::new();
        let mut files: Vec<_> = std::fs::read_dir(dir.join("games")).unwrap().flatten().map(|e| e.path()).collect();
        files.sort();
        for f in files {
            for line in std::fs::read_to_string(&f).unwrap_or_default().lines().filter(|l| !l.trim().is_empty()) {
                let r = serde_json::from_str::<Value>(line).ok().and_then(|v| Rec::from_json(&v));
                let r = r.unwrap_or_else(|| panic!("{}: bad line {line}", f.display()));
                // ladder.json "exclude_decks": games with these decks stay on file but count for nothing
                let out = |d: &str| cfg["exclude_decks"].as_array().map_or(false, |a| a.iter().any(|x| x.as_str() == Some(d)));
                if seen.insert(r.key()) && (count_all || !(out(&r.da) || out(&r.db))) {
                    games.push(r);
                }
            }
        }
        Ladder { dir: dir.to_path_buf(), cfg, entries, games }
    }

    fn save_entries(&self) {
        write_json(&self.dir.join("entries.json"), &serde_json::to_value(&self.entries).unwrap());
    }

    fn decks(&self) -> Vec<(String, String)> {
        self.cfg["decks"]
            .as_array()
            .expect("ladder.json decks")
            .iter()
            .map(|d| (d["name"].as_str().unwrap().to_string(), d["archetype"].as_str().unwrap_or("other").to_string()))
            .collect()
    }

    fn archetype(&self, deck: &str) -> String {
        self.decks().into_iter().find(|d| d.0 == deck).map_or("other".into(), |d| d.1)
    }

    /// every pair of the decks and every mirror: block b plays pairs[b % len]
    fn pairs(&self) -> Vec<(String, String)> {
        let d: Vec<String> = self.decks().into_iter().map(|d| d.0).collect();
        let mut out = Vec::new();
        for i in 0..d.len() {
            for j in i + 1..d.len() {
                out.push((d[i].clone(), d[j].clone()));
            }
        }
        out.extend(d.iter().map(|n| (n.clone(), n.clone())));
        // a fixed shuffle, so a run of fewer blocks than pairings still mixes the decks
        let mut s = 2026u64;
        let mut keyed: Vec<(u64, (String, String))> = out.into_iter().map(|p| (rnd(&mut s), p)).collect();
        keyed.sort();
        keyed.into_iter().map(|k| k.1).collect()
    }

    fn gauntlet(&self) -> Vec<(String, String)> {
        self.cfg["gauntlet"]
            .as_array()
            .expect("ladder.json gauntlet")
            .iter()
            .map(|g| (g["label"].as_str().unwrap().to_string(), g["bot"].as_str().unwrap().to_string()))
            .collect()
    }
}

fn commit() -> String {
    let run = |args: &[&str]| {
        std::process::Command::new("git").args(args).output().ok().map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
    };
    let head = run(&["rev-parse", "--short", "HEAD"]).filter(|s| !s.is_empty()).unwrap_or_else(|| "unknown".into());
    // only the engine and bots decide how a bot plays
    let dirty = run(&["status", "--porcelain", "--", concat!(env!("CARGO_MANIFEST_DIR"), "/src"), concat!(env!("CARGO_MANIFEST_DIR"), "/data")])
        .map_or(false, |s| !s.is_empty());
    if dirty { format!("{head}+dirty") } else { head }
}

fn today() -> String {
    std::process::Command::new("date")
        .args(["-u", "+%Y-%m-%d"])
        .output()
        .ok()
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
        .unwrap_or_default()
}

/// Registers the entry (or checks it against the one on file). Returns the roster bot name.
fn register(l: &mut Ladder, label: &str, bot: &str, note: &str, commit: &str, force: bool) {
    roster::resolve(bot).unwrap_or_else(|e| panic!("{label}: {e}"));
    assert!(
        !label.is_empty() && label.chars().all(|c| c.is_ascii_alphanumeric() || "-_+.@".contains(c)),
        "label {label}: letters, digits and -_+.@ only (it names a file)"
    );
    if let Some(e) = l.entries.get(label) {
        let (b0, c0) = (e["bot"].as_str().unwrap_or(""), e["commit"].as_str().unwrap_or(""));
        if b0 != bot {
            panic!("{label} is already on the ladder as bot \"{b0}\"; pick a new label for \"{bot}\"");
        }
        if c0 != commit && !force {
            panic!(
                "{label} was rated at commit {c0} and the code is now {commit}: the same name may play differently. \
                 Add it under a new label, or pass --same-version if the bot's play has not changed."
            );
        }
        return;
    }
    l.entries.insert(label.into(), json!({"bot": bot, "commit": commit, "added": today(), "note": note}));
}

struct Job {
    a: String,
    b: String,
    bot_a: String,
    bot_b: String,
    block: u64,
    k: u8,
}

/// Plays the jobs not already on file, appending each game to games/<file>.jsonl as it finishes.
fn play(l: &mut Ladder, jobs: Vec<(Job, String)>, threads: usize, only_decks: &[String]) {
    let have: HashSet<_> = l.games.iter().map(|r| r.key()).collect();
    let seed0 = l.cfg["seed"].as_u64().unwrap_or(1);
    let pairs = l.pairs();
    let mut todo = Vec::new();
    for (j, file) in jobs {
        let seed = seed0 + j.block;
        let probe = Rec { a: j.a.clone(), b: j.b.clone(), da: String::new(), db: String::new(), block: j.block, k: j.k, seed, a_first: false, w: 0.0, turns: 0 };
        // pairings with an excluded deck are skipped, not renumbered: every other block keeps its decks and seed
        let (d0, d1) = &pairs[j.block as usize % pairs.len()];
        let out = |d: &str| l.cfg["exclude_decks"].as_array().map_or(false, |a| a.iter().any(|x| x.as_str() == Some(d)));
        // --only-decks: just the pairings with one of these decks (a run about one deck)
        let only = |d: &str| only_decks.is_empty() || only_decks.iter().any(|x| x == d);
        if !have.contains(&probe.key()) && !out(d0) && !out(d1) && (only(d0) || only(d1)) {
            todo.push((j, file));
        }
    }
    if todo.is_empty() {
        eprintln!("nothing to play: every game asked for is already on file");
        return;
    }
    eprintln!("playing {} games on {threads} threads", todo.len());
    let total = todo.len();
    let todo = Arc::new(todo);
    let next = Arc::new(Mutex::new(0usize));
    let out: Arc<Mutex<(Vec<Rec>, HashMap<String, std::fs::File>)>> = Arc::new(Mutex::new((Vec::new(), HashMap::new())));
    let dir = l.dir.clone();
    let t0 = Instant::now();
    let workers: Vec<_> = (0..threads.max(1))
        .map(|_| {
            let (todo, next, out, pairs, dir) = (todo.clone(), next.clone(), out.clone(), pairs.clone(), dir.clone());
            std::thread::spawn(move || loop {
                let i = {
                    let mut n = next.lock().unwrap();
                    *n += 1;
                    *n - 1
                };
                let Some((j, file)) = todo.get(i) else { break };
                let (seat, first) = (j.k % 2, j.k / 2);
                let s = seed0 + j.block;
                let (d0n, d1n) = &pairs[j.block as usize % pairs.len()];
                let pa = roster::build(&j.bot_a, s * 13 + 1 + seat as u64).unwrap_or_else(|e| panic!("{e}"));
                let pb = roster::build(&j.bot_b, s * 13 + 2 - seat as u64).unwrap_or_else(|e| panic!("{e}"));
                let (d0, d1) = (deck(d0n).unwrap_or_else(|| panic!("no deck {d0n}")), deck(d1n).unwrap_or_else(|| panic!("no deck {d1n}")));
                let mut g = if seat == 0 { Game::new([&d0, &d1], [pa, pb], s, Some(first)) } else { Game::new([&d0, &d1], [pb, pa], s, Some(first)) };
                let w = match g.play_game() {
                    Some(x) if x == seat => 1.0,
                    Some(_) => 0.0,
                    None => 0.5,
                };
                let (da, db) = if seat == 0 { (d0n, d1n) } else { (d1n, d0n) };
                let r = Rec { a: j.a.clone(), b: j.b.clone(), da: da.clone(), db: db.clone(), block: j.block, k: j.k, seed: s, a_first: first == seat, w, turns: g.turn as i64 };
                let mut o = out.lock().unwrap();
                let f = o.1.entry(file.clone()).or_insert_with(|| {
                    let p = dir.join("games").join(format!("{file}.jsonl"));
                    std::fs::OpenOptions::new().create(true).append(true).open(&p).unwrap_or_else(|e| panic!("{}: {e}", p.display()))
                });
                writeln!(f, "{}", r.to_json()).unwrap();
                o.0.push(r);
                let n = o.0.len();
                if n % 100 == 0 || n == total {
                    eprintln!("  {n}/{total} games ({:.0}s)", t0.elapsed().as_secs_f64());
                }
            })
        })
        .collect();
    for w in workers {
        w.join().unwrap();
    }
    let recs = std::mem::take(&mut out.lock().unwrap().0);
    l.games.extend(recs);
}

fn sigmoid(x: f64) -> f64 {
    1.0 / (1.0 + (-x).exp())
}

/// Solves A x = b in place (Gaussian elimination with partial pivoting); A is small.
fn solve(mut a: Vec<Vec<f64>>, mut b: Vec<f64>) -> Vec<f64> {
    let n = b.len();
    for c in 0..n {
        let p = (c..n).max_by(|&i, &j| a[i][c].abs().partial_cmp(&a[j][c].abs()).unwrap()).unwrap();
        a.swap(c, p);
        b.swap(c, p);
        let d = a[c][c];
        for r in c + 1..n {
            let f = a[r][c] / d;
            if f != 0.0 {
                for k in c..n {
                    a[r][k] -= f * a[c][k];
                }
                b[r] -= f * b[c];
            }
        }
    }
    for c in (0..n).rev() {
        for k in c + 1..n {
            b[c] -= a[c][k] * b[k];
        }
        b[c] /= a[c][c];
    }
    b
}

/// The games as model rows: P(a wins) = sigmoid(r[a] - r[b] + d[da] - d[db] + (a first ? f : -f)).
/// Parameters: entries, then decks, then the first-player edge. All in natural-log odds.
struct Model {
    labels: Vec<String>,
    decks: Vec<String>,
    /// (a, b, deck a, deck b, a first, score, block)
    rows: Vec<(usize, usize, usize, usize, bool, f64, u64)>,
    anchor: usize,
}

impl Model {
    fn new(l: &Ladder) -> Model {
        let mut labels: Vec<String> = l.games.iter().flat_map(|r| [r.a.clone(), r.b.clone()]).collect();
        labels.sort();
        labels.dedup();
        let mut decks: Vec<String> = l.games.iter().flat_map(|r| [r.da.clone(), r.db.clone()]).collect();
        decks.sort();
        decks.dedup();
        let li = |s: &str| labels.iter().position(|x| x == s).unwrap();
        let di = |s: &str| decks.iter().position(|x| x == s).unwrap();
        let rows = l.games.iter().map(|r| (li(&r.a), li(&r.b), di(&r.da), di(&r.db), r.a_first, r.w, r.block)).collect();
        let anchor_name = l.cfg["anchor"].as_str().unwrap_or("mooo");
        let anchor = labels.iter().position(|x| x == anchor_name).unwrap_or(0);
        Model { labels, decks, rows, anchor }
    }

    fn n(&self) -> usize {
        self.labels.len() + self.decks.len() + 1
    }

    /// Newton's method on the penalised likelihood; `wt(block)` weights each game (1 for the plain fit, the
    /// resample count for a bootstrap replicate). Returns the parameters with the anchor at 0, and the Hessian.
    fn fit(&self, wt: &dyn Fn(u64) -> f64) -> (Vec<f64>, Vec<Vec<f64>>) {
        let (ne, nd, n) = (self.labels.len(), self.decks.len(), self.n());
        let mut x = vec![0.0; n];
        // a weak pull to 0 keeps unbeaten entries finite and the deck strengths identified (they only enter as
        // differences); the anchor is pinned hard
        let ridge = |i: usize| if i == self.anchor { 1e6 } else if i < ne { 1e-3 } else { 1e-2 };
        let mut h = vec![vec![0.0; n]; n];
        for _ in 0..50 {
            let mut g = vec![0.0; n];
            h = vec![vec![0.0; n]; n];
            for i in 0..n {
                g[i] = -ridge(i) * x[i];
                h[i][i] = ridge(i);
            }
            for &(a, b, da, db, af, w, block) in &self.rows {
                let wgt = wt(block);
                if wgt == 0.0 {
                    continue;
                }
                let idx = [(a, 1.0), (b, -1.0), (ne + da, 1.0), (ne + db, -1.0), (ne + nd, if af { 1.0 } else { -1.0 })];
                let z: f64 = idx.iter().map(|&(i, s)| s * x[i]).sum();
                let p = sigmoid(z);
                for &(i, si) in &idx {
                    g[i] += wgt * si * (w - p);
                    for &(j, sj) in &idx {
                        h[i][j] += wgt * si * sj * p * (1.0 - p);
                    }
                }
            }
            let step = solve(h.clone(), g);
            let big = step.iter().fold(0.0f64, |m, s| m.max(s.abs()));
            // damp wild steps (separated data)
            let f = if big > 3.0 { 3.0 / big } else { 1.0 };
            for i in 0..n {
                x[i] += f * step[i];
            }
            if big < 1e-9 {
                break;
            }
        }
        (x, h)
    }

    /// One entry's rating refitted on a subset of its games (the rest of the model held at `x`): (rating in
    /// log odds, standard error, games, score). None with no games in the subset.
    fn refit(&self, x: &[f64], e: usize, keep: &dyn Fn(usize, usize) -> bool) -> Option<(f64, f64, usize, f64)> {
        let (ne, nd) = (self.labels.len(), self.decks.len());
        // (offset without the entry's own rating, score)
        let mut sub = Vec::new();
        for &(a, b, da, db, af, w, _) in &self.rows {
            let f = if af { x[ne + nd] } else { -x[ne + nd] };
            if a == e && keep(da, db) {
                sub.push((-x[b] + x[ne + da] - x[ne + db] + f, w));
            } else if b == e && keep(db, da) {
                sub.push((-x[a] + x[ne + db] - x[ne + da] - f, 1.0 - w));
            }
        }
        if sub.is_empty() {
            return None;
        }
        let mut r = x[e];
        let mut info = 0.0;
        for _ in 0..50 {
            let (mut g, mut hh) = (-1e-3 * r, 1e-3);
            for &(off, w) in &sub {
                let p = sigmoid(r + off);
                g += w - p;
                hh += p * (1.0 - p);
            }
            info = hh;
            let step = (g / hh).clamp(-3.0, 3.0);
            r += step;
            if step.abs() < 1e-9 {
                break;
            }
        }
        let score = sub.iter().map(|s| s.1).sum::<f64>() / sub.len() as f64;
        Some((r, 1.0 / info.sqrt(), sub.len(), score))
    }
}

/// splitmix64
fn rnd(s: &mut u64) -> u64 {
    *s = s.wrapping_add(0x9E3779B97F4A7C15);
    let mut z = *s;
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB);
    z ^ (z >> 31)
}

fn rate(l: &Ladder, boot: usize) {
    if l.games.is_empty() {
        println!("no games on the ladder yet: run `ladder init`");
        return;
    }
    let m = Model::new(l);
    let (ne, nd) = (m.labels.len(), m.decks.len());
    let (x, _) = m.fit(&|_| 1.0);
    let r0 = l.cfg["anchor_rating"].as_f64().unwrap_or(1500.0);
    let elo = |v: f64| r0 + SCALE * (v - x[m.anchor]);

    // error bars: resample whole blocks (a block is one seed, shared by every entry), refit, take the 2.5-97.5%
    // range. Blocks rather than games, because the games of a block share their shuffles.
    let mut blocks: Vec<u64> = m.rows.iter().map(|r| r.6).collect();
    blocks.sort();
    blocks.dedup();
    let mut reps: Vec<Vec<f64>> = Vec::new();
    let mut s = 12345u64;
    for _ in 0..boot {
        let mut cnt: HashMap<u64, f64> = HashMap::new();
        for _ in 0..blocks.len() {
            *cnt.entry(blocks[(rnd(&mut s) % blocks.len() as u64) as usize]).or_default() += 1.0;
        }
        let (xb, _) = m.fit(&|b| cnt.get(&b).copied().unwrap_or(0.0));
        reps.push(xb.iter().map(|v| SCALE * (v - xb[m.anchor])).collect());
    }
    let range = |i: usize| -> (f64, f64) {
        if reps.is_empty() {
            return (f64::NAN, f64::NAN);
        }
        let mut v: Vec<f64> = reps.iter().map(|r| r[i]).collect();
        v.sort_by(|a, b| a.partial_cmp(b).unwrap());
        let q = |p: f64| v[((v.len() - 1) as f64 * p).round() as usize];
        (q(0.025), q(0.975))
    };

    let mut archs: Vec<String> = m.decks.iter().map(|d| l.archetype(d)).collect();
    let deck_arch = archs.clone();
    archs.sort();
    archs.dedup();
    // control first: it is the gap the project is about
    archs.sort_by_key(|a| match a.as_str() {
        "control" => 0,
        "midrange" => 1,
        "aggro" => 2,
        _ => 3,
    });

    let mut order: Vec<usize> = (0..ne).collect();
    order.sort_by(|&a, &b| x[b].partial_cmp(&x[a]).unwrap());
    let mut md = String::new();
    md += "# Bot rating ladder\n\n";
    md += "Generated by `ladder rate` (rust/src/bin/ladder.rs) from the games in `games/`. Do not edit by hand.\n\n";
    md += &format!(
        "Bradley-Terry ratings on the Elo scale, `{}` fixed at {r0:.0}. 100 points is about 64% against an equal deck, \
         200 about 76%. The +- column is a 95% range from resampling whole seed blocks ({} blocks, {} games, {} resamples); \
         it is relative to the anchor, so `ladder compare A B` is the sharper test between two entries.\n\n",
        m.labels[m.anchor],
        blocks.len(),
        m.rows.len(),
        boot
    );
    md += "## Ratings\n\n";
    md += &format!("| # | entry | rating | 95% range | games | score |{} bot | commit | added |\n", archs.iter().map(|a| format!(" on {a} |")).collect::<String>());
    md += &format!("|---|---|---|---|---|---|{}---|---|---|\n", "---|".repeat(archs.len()));
    let fmt_cell = |r: Option<(f64, f64, usize, f64)>| match r {
        Some((v, se, _, _)) => format!(" {:.0} ±{:.0} |", elo(v), 1.96 * SCALE * se),
        None => " |".to_string(),
    };
    for (rank, &e) in order.iter().enumerate() {
        let (lo, hi) = range(e);
        let all = m.refit(&x, e, &|_, _| true).unwrap();
        let cells: String = archs.iter().map(|a| fmt_cell(m.refit(&x, e, &|own, _| &deck_arch[own] == a))).collect();
        let ent = l.entries.get(&m.labels[e]);
        let get = |k: &str| ent.and_then(|v| v[k].as_str()).unwrap_or("").to_string();
        md += &format!(
            "| {} | **{}** | {:.0} | {} | {} | {:.1}% |{} `{}` | {} | {} |\n",
            rank + 1,
            m.labels[e],
            elo(x[e]),
            if e == m.anchor { "anchor".to_string() } else { format!("{:.0} to {:.0}", r0 + lo, r0 + hi) },
            all.2,
            100.0 * all.3,
            cells,
            get("bot"),
            get("commit"),
            get("added"),
        );
    }
    md += "\n\"on control\" and the like: the entry's rating from only the games where it piloted a deck of that archetype (deck strength taken out), ± 1.96 standard errors.\n\n";
    md += "## Against each archetype\n\nThe entry's rating from only the games where the other side piloted a deck of that archetype.\n\n";
    md += &format!("| entry |{}\n|---|{}\n", archs.iter().map(|a| format!(" vs {a} |")).collect::<String>(), "---|".repeat(archs.len()));
    for &e in &order {
        let cells: String = archs.iter().map(|a| fmt_cell(m.refit(&x, e, &|_, opp| &deck_arch[opp] == a))).collect();
        md += &format!("| **{}** |{}\n", m.labels[e], cells);
    }
    md += "\n## By deck piloted\n\nScore (wins + half the draws) with each deck in hand, over all opponents.\n\n";
    md += &format!("| entry |{}\n|---|{}\n", m.decks.iter().map(|d| format!(" {d} |")).collect::<String>(), "---|".repeat(nd));
    for &e in &order {
        let cells: String = (0..nd)
            .map(|d| match m.refit(&x, e, &|own, _| own == d) {
                Some((_, _, n, sc)) => format!(" {:.0}% ({n}) |", 100.0 * sc),
                None => " |".into(),
            })
            .collect();
        md += &format!("| **{}** |{}\n", m.labels[e], cells);
    }
    md += "\n## Decks\n\nDeck strength fitted alongside the bots (Elo points, average deck = 0), and the edge for going first.\n\n| deck | archetype | strength |\n|---|---|---|\n";
    let mean = x[ne..ne + nd].iter().sum::<f64>() / nd as f64;
    let mut dorder: Vec<usize> = (0..nd).collect();
    dorder.sort_by(|&a, &b| x[ne + b].partial_cmp(&x[ne + a]).unwrap());
    for d in dorder {
        md += &format!("| {} | {} | {:+.0} |\n", m.decks[d], deck_arch[d], SCALE * (x[ne + d] - mean));
    }
    md += &format!("\nGoing first is worth {:+.0} points.\n", 2.0 * SCALE * x[ne + nd]);
    let notes: Vec<String> = order
        .iter()
        .filter_map(|&e| {
            let n = l.entries.get(&m.labels[e])?["note"].as_str()?;
            (!n.is_empty()).then(|| format!("- **{}**: {n}\n", m.labels[e]))
        })
        .collect();
    if !notes.is_empty() {
        md += &format!("\n## Notes\n\n{}", notes.concat());
    }
    std::fs::write(l.dir.join("LADDER.md"), &md).unwrap();
    println!("{md}");
}

/// A against B on the games they share: same opponent, same block, same seat and turn order.
fn compare(l: &Ladder, a: &str, b: &str, by_deck: bool) {
    // (opponent, block, k as seen by the entry) -> (score, own deck)
    let view = |who: &str| -> HashMap<(String, u64, u8, u64, String), (f64, String)> {
        let mut out = HashMap::new();
        for r in &l.games {
            // the seed and decks are part of the key, so games from before a change of the deck pool never pair
            if r.a == who {
                out.insert((r.b.clone(), r.block, r.k, r.seed, format!("{} v {}", r.da, r.db)), (r.w, r.da.clone()));
            } else if r.b == who {
                out.insert((r.a.clone(), r.block, r.k ^ 1, r.seed, format!("{} v {}", r.db, r.da)), (1.0 - r.w, r.db.clone()));
            }
        }
        out
    };
    let (va, vb) = (view(a), view(b));
    // block -> group -> (sum of a - b, games)
    let mut per: BTreeMap<String, BTreeMap<u64, (f64, f64)>> = BTreeMap::new();
    let mut tot: BTreeMap<String, (f64, f64, f64)> = BTreeMap::new();
    for (k, (wa, deck)) in &va {
        let Some((wb, _)) = vb.get(k) else { continue };
        let mut groups = vec!["all".to_string(), format!("on {}", l.archetype(deck)), format!("vs {}", k.0)];
        if by_deck {
            groups.push(format!("piloting {deck}"));
        }
        for group in groups {
            let e = per.entry(group.clone()).or_default().entry(k.1).or_default();
            e.0 += wa - wb;
            e.1 += 1.0;
            let t = tot.entry(group).or_default();
            t.0 += wa;
            t.1 += wb;
            t.2 += 1.0;
        }
    }
    if per.is_empty() {
        println!("{a} and {b} share no games (same opponent, block, seat and turn order)");
        return;
    }
    println!("{a} minus {b}, on the games they share (same opponent, deck, seat, turn order and seed)");
    println!("{:34} {:>6} {:>8} {:>8} {:>16}", "", "games", a, b, "difference");
    let mut keys: Vec<&String> = per.keys().collect();
    keys.sort_by_key(|k| (if *k == "all" { 0 } else if k.starts_with("on ") { 1 } else if k.starts_with("vs ") { 2 } else { 3 }, (*k).clone()));
    for g in keys {
        let blocks = &per[g];
        let t = tot[g];
        // a ratio estimate over blocks: mean difference per game, its error from the spread between blocks
        let n: f64 = blocks.values().map(|v| v.1).sum();
        let mean = blocks.values().map(|v| v.0).sum::<f64>() / n;
        let nb = blocks.len() as f64;
        let var = blocks.values().map(|v| (v.0 - mean * v.1).powi(2)).sum::<f64>() / (nb - 1.0).max(1.0);
        let se = (nb * var).sqrt() / n;
        println!(
            "{:34} {:6.0} {:7.1}% {:7.1}% {:+7.1} ± {:.1} pts{}",
            g,
            n,
            100.0 * t.0 / t.2,
            100.0 * t.1 / t.2,
            100.0 * mean,
            196.0 * se,
            if mean.abs() > 1.96 * se && nb > 1.0 { "  *" } else { "" }
        );
    }
    println!("± is a 95% range from the spread between seed blocks; * marks a difference outside it.");
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let cmd = args.get(1).map(|s| s.as_str()).unwrap_or("");
    let arg = |name: &str| args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str());
    let all = |name: &str| -> Vec<String> { args.iter().enumerate().filter(|(_, a)| *a == name).filter_map(|(i, _)| args.get(i + 1).cloned()).collect() };
    let dir = arg("--dir").map(PathBuf::from).unwrap_or_else(|| Path::new(env!("CARGO_MANIFEST_DIR")).join("../results/ladder"));
    let threads: usize =
        arg("--threads").map(|x| x.parse().unwrap()).unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()));
    let boot: usize = arg("--boot").map_or(200, |x| x.parse().unwrap());
    let mut l = Ladder::load(&dir, matches!(cmd, "init" | "add"));
    let blocks: u64 = arg("--blocks").map(|x| x.parse().unwrap()).unwrap_or_else(|| l.cfg["blocks"].as_u64().unwrap_or(36));
    let force = args.iter().any(|a| a == "--same-version");
    let only_decks: Vec<String> = arg("--only-decks").map_or(Vec::new(), |x| x.split(',').map(String::from).collect());
    let block_jobs = |a: &(String, String), b: &(String, String), file: &str| -> Vec<(Job, String)> {
        (0..blocks)
            .flat_map(|block| (0..4u8).map(move |k| (block, k)))
            .map(|(block, k)| (Job { a: a.0.clone(), b: b.0.clone(), bot_a: a.1.clone(), bot_b: b.1.clone(), block, k }, file.to_string()))
            .collect()
    };
    match cmd {
        "init" => {
            let c = commit();
            let g = l.gauntlet();
            for (label, bot) in &g {
                register(&mut l, label, bot, "", &c, force);
            }
            l.save_entries();
            let mut jobs = Vec::new();
            for i in 0..g.len() {
                for j in 0..i {
                    jobs.extend(block_jobs(&g[i], &g[j], &g[i].0));
                }
            }
            play(&mut l, jobs, threads, &only_decks);
            rate(&Ladder::load(&dir, false), boot);
        }
        "add" => {
            let (names, bots) = (all("--name"), all("--bot"));
            assert!(!names.is_empty() && names.len() == bots.len(), "add: give --name LABEL --bot SPEC for each new entry");
            let c = commit();
            let note = arg("--note").unwrap_or("");
            for (n, b) in names.iter().zip(&bots) {
                register(&mut l, n, b, note, &c, force);
            }
            l.save_entries();
            let opps: Vec<(String, String)> = match arg("--vs") {
                None => l.gauntlet(),
                Some(list) => list
                    .split(',')
                    .map(|o| {
                        let e = l.entries.get(o).unwrap_or_else(|| panic!("--vs {o}: not on the ladder"));
                        (o.to_string(), e["bot"].as_str().unwrap().to_string())
                    })
                    .collect(),
            };
            // --opp-suffix: added to each opponent's bot name for this run, for a build where a feature is on by
            // default and the opponents must play as they did when they were rated ("-nodeep")
            let sfx = arg("--opp-suffix").unwrap_or("");
            let opps: Vec<(String, String)> = opps.into_iter().map(|(l, b)| (l, format!("{b}{sfx}"))).collect();
            let new: Vec<(String, String)> = names.iter().cloned().zip(bots.iter().cloned()).collect();
            let mut jobs = Vec::new();
            for (i, n) in new.iter().enumerate() {
                for o in opps.iter().filter(|o| o.0 != n.0) {
                    jobs.extend(block_jobs(n, o, &n.0));
                }
                if args.iter().any(|a| a == "--among") {
                    for o in &new[..i] {
                        jobs.extend(block_jobs(n, o, &n.0));
                    }
                }
            }
            play(&mut l, jobs, threads, &only_decks);
            rate(&Ladder::load(&dir, false), boot);
        }
        "rate" => rate(&l, boot),
        "compare" => match (args.get(2), args.get(3)) {
            (Some(a), Some(b)) => compare(&l, a, b, args.iter().any(|x| x == "--by-deck")),
            _ => eprintln!("ladder compare A B"),
        },
        _ => eprintln!("ladder init | add --name L --bot SPEC [--vs a,b] [--among] [--blocks N] [--note ..] | rate | compare A B   (see rust/src/bin/ladder.rs)"),
    }
}
