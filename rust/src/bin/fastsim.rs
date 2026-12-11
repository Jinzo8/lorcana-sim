//! Fast bulk games without search: random or rule-based bots, named or random decks, many threads, with a per-card
//! ability report. For quick card-ability checks and for bot or training runs where search is too slow.
//!
//!     fastsim [--bots random|mooo-turnplan|mooo|a,b] [--decks proven|classic|random|a,b,..] [--games 10000]
//!             [--seed 1] [--threads 4] [--include id,id,..] [--out games.jsonl] [--cards cards.csv]
//!             [--min-plays 20] [--no-stats] [--matchup]
//!
//! --bots     one name for both seats, or two names (they swap seats every other game). "random" plays uniformly
//!            random legal moves (~25,000 games/s on 4 threads); any roster name works (bot/roster.rs):
//!            "mooo-turnplan" (rules only, ~180 games/s), "mooo" (turn planner, ~18 games/s). Search bots work too,
//!            but slowly. Default: random.
//! --decks    a deck pool (cards::deck_pool, or "s14": every named deck with a set 14 card), or "random": every game
//!            both players get 15 random non-legacy cards x4, so every card in the pool gets played; "random:POOL"
//!            draws those cards only from that deck pool's cards (e.g. random:s14). Default: random.
//! --matchup  with exactly two named decks: every game is deck A vs deck B (no mirrors); the decks swap seats every
//!            fourth game, so each deck plays first and second, and with each bot, equally often.
//! --include  card ids (e.g. "C14_16") put into every random deck as 4 copies each, to test those cards' abilities.
//! --out      one JSON line per game (seed, bots, decks, first, winner, turns, lore, crash).
//! --cards    per-card CSV: games in a deck, win rate of the deck holding it, times played / quested / challenged /
//!            activated, and how often each ability hook fired and changed the game (stats.rs).
//! --no-stats skips the ability counters (about 2x faster with random bots).
//! --log DIR  training positions (learn::data shard format, read by policy_train and learn::data::Data): every
//!            decision with 2+ legal moves where the bot didn't ink, as the mover saw it (policy::observe, no hidden
//!            cards), with the move the bot picked as the target. The flag bit F_WON marks positions whose mover won
//!            the game, for value training; split by game key "fastsim:SEED" (learn::data::split_of). Each worker
//!            writes DIR/f<seed>_w<worker>_<n>.bin.gz every --per-shard games (default 500). --log-every N keeps
//!            every N-th decision (default 1). Data stays out of git: keep DIR under data/.
//!
//! Prints a summary: speed, win rates by bot, seat and deck, game length, games with no winner, crashes with their
//! seeds (each game is caught, so one engine panic doesn't stop the run; replay it with --seed S --games 1
//! --threads 1), and the cards whose abilities never changed the game in at least --min-plays plays.
//! Game i uses seed+i for the deal, the decks and the bots; first player alternates, so the same arguments replay
//! the same games.
use std::collections::BTreeMap;
use std::io::Write;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use lorcana::bot::roster;
use lorcana::cards::{by_id, card, db, deck, deck_pool, CardType};
use lorcana::game::Action;
use lorcana::learn::data::{write_shard, RawPos, F_WON};
use lorcana::learn::distill::{to_raw, Rec};
use lorcana::learn::policy::CtxTracker;
use lorcana::generic;
use lorcana::policy::{AskInfo, Choice, Policy, RandomPolicy};
use lorcana::rng::PyRandom;
use lorcana::stats::{self, CardCount, Paused, HOOK_NAMES, N_HOOKS};
use lorcana::{Game, Uid};

/// What a policy chose, per card def idx: [played, quested, challenged, activated].
type Moves = Arc<Mutex<Vec<[u64; 4]>>>;

/// Counts the moves its policy picks and pauses the ability counters while it thinks.
struct Watched {
    pol: Box<dyn Policy>,
    moves: Option<Vec<[u64; 4]>>,
    /// where the counts go when the game is dropped
    sink: Moves,
    /// --log: the decisions recorded so far (every --log-every-th non-ink move with 2+ legal moves)
    log: Option<(Arc<Mutex<Vec<Rec>>>, CtxTracker, u64, u64)>,
}

impl Watched {
    fn note(&mut self, g: &Game, u: Uid, k: usize) {
        if let Some(m) = self.moves.as_mut() {
            let i = g.c(u).d.idx as usize;
            if m.len() <= i {
                m.resize(i + 1, [0; 4]);
            }
            m[i][k] += 1;
        }
    }
}

impl Policy for Watched {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        let _p = Paused::new();
        self.pol.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let i = {
            let _p = Paused::new();
            self.pol.choose_action(g, p, actions)
        };
        if let Some((recs, ctx, every, n)) = self.log.as_mut() {
            if actions.len() >= 2 && !matches!(actions[i], Action::Ink(_)) {
                *n += 1;
                if *n % *every == 0 {
                    let _p = Paused::new();
                    let zero = vec![0.0; actions.len()];
                    let c = ctx.get(g);
                    recs.lock().unwrap().push(Rec::new(g, p, actions, &c, &zero, &zero, i, i, vec![None; actions.len()]));
                }
            }
            ctx.record(g, &actions[i]);
        }
        match &actions[i] {
            Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) => self.note(g, *u, 0),
            Action::Quest(u) => self.note(g, *u, 1),
            Action::Challenge(u, _) => self.note(g, *u, 2),
            Action::Ability(u, ..) | Action::GenAbility(u, _) => self.note(g, *u, 3),
            _ => {}
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let _p = Paused::new();
        self.pol.choose(g, p, kind, options, info)
    }
    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        let _p = Paused::new();
        self.pol.decide(g, p, kind, default, uid)
    }
    fn prefer(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Uid], default: Uid) -> Uid {
        let _p = Paused::new();
        self.pol.prefer(g, p, kind, options, default)
    }
    fn typed_decisions(&self) -> bool {
        self.pol.typed_decisions()
    }
    fn has_decide(&self) -> bool {
        self.pol.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.pol.has_prefer()
    }
}

impl Drop for Watched {
    fn drop(&mut self) {
        if let Some(m) = self.moves.take() {
            let mut s = self.sink.lock().unwrap();
            if s.len() < m.len() {
                s.resize(m.len(), [0; 4]);
            }
            for (a, b) in s.iter_mut().zip(m.iter()) {
                for k in 0..4 {
                    a[k] += b[k];
                }
            }
        }
    }
}

fn make_bot(name: &str, seed: u64) -> Box<dyn Policy> {
    if name == "random" {
        Box::new(RandomPolicy::new(seed, None))
    } else {
        roster::build(name, seed).unwrap_or_else(|e| panic!("bot {name}: {e}"))
    }
}

fn random_pile(rng: &mut PyRandom, pool: &[u16], include: &[u16]) -> Vec<u16> {
    let mut v = Vec::with_capacity(60);
    for &c in include.iter().take(15) {
        v.extend([c; 4]);
    }
    while v.len() < 60 {
        let c = pool[rng.randbelow(pool.len())];
        v.extend([c; 4]);
    }
    v
}

struct Cfg {
    bots: [String; 2],
    decks: Vec<String>,
    random_decks: bool,
    matchup: bool,
    include: Vec<u16>,
    pool: Vec<u16>,
    seed: u64,
    stats: bool,
    log_every: u64,
}

#[derive(Default)]
struct Agg {
    games: u64,
    turns: u64,
    no_winner: u64,
    first_wins: u64,
    /// bot name -> [games, wins]
    bots: BTreeMap<String, [u64; 2]>,
    /// (bot, seat) -> [games, wins]
    seats: BTreeMap<(String, u8), [u64; 2]>,
    /// deck name -> [games, wins] (named decks only)
    decks: BTreeMap<String, [u64; 2]>,
    /// card idx -> [games in a deck, wins of that deck]
    in_deck: BTreeMap<u16, [u64; 2]>,
    crashes: Vec<(u64, String)>,
    /// training positions written (--log)
    positions: u64,
}

fn add(m: &mut [u64; 2], won: bool) {
    m[0] += 1;
    m[1] += won as u64;
}

fn play(cfg: &Cfg, i: u64, moves: &Moves, agg: &mut Agg, log: Option<&mut Vec<RawPos>>) -> serde_json::Value {
    let s = cfg.seed + i;
    let mut rng = PyRandom::new(s.wrapping_mul(7919).wrapping_add(17));
    let swap = (i / 2) % 2 == 1;
    let names = if swap { [cfg.bots[1].clone(), cfg.bots[0].clone()] } else { cfg.bots.clone() };
    let (dn, dk): ([String; 2], [Vec<u16>; 2]) = if cfg.random_decks {
        let a = random_pile(&mut rng, &cfg.pool, &cfg.include);
        let b = random_pile(&mut rng, &cfg.pool, &cfg.include);
        (["random".into(), "random".into()], [a, b])
    } else if cfg.matchup {
        let sw = (i / 4) % 2 == 1;
        let (a, b) = if sw { (cfg.decks[1].clone(), cfg.decks[0].clone()) } else { (cfg.decks[0].clone(), cfg.decks[1].clone()) };
        let (da, db) = (deck(&a).unwrap(), deck(&b).unwrap());
        ([a, b], [da, db])
    } else {
        let a = rng.choice(&cfg.decks).clone();
        let b = rng.choice(&cfg.decks).clone();
        let (da, db) = (deck(&a).unwrap(), deck(&b).unwrap());
        ([a, b], [da, db])
    };
    let first = (i % 2) as u8;
    let recs: [Arc<Mutex<Vec<Rec>>>; 2] = Default::default();
    let pols: [Box<dyn Policy>; 2] = [0, 1].map(|q: u64| {
        Box::new(Watched {
            pol: make_bot(&names[q as usize], s * 13 + 1 + q),
            moves: cfg.stats.then(Vec::new),
            sink: moves.clone(),
            log: log.is_some().then(|| (recs[q as usize].clone(), CtxTracker::default(), cfg.log_every, 0)),
        }) as Box<dyn Policy>
    });
    let res = catch_unwind(AssertUnwindSafe(|| {
        let mut g = Game::new([&dk[0], &dk[1]], pols, s, Some(first));
        let w = g.play_game();
        (w, g.turn, [g.players[0].lore, g.players[1].lore])
    }));
    match res {
        Ok((w, turn, lore)) => {
            agg.games += 1;
            agg.turns += turn as u64;
            match w {
                None => agg.no_winner += 1,
                Some(x) if x == first => agg.first_wins += 1,
                _ => {}
            }
            for q in 0..2u8 {
                let won = w == Some(q);
                add(agg.bots.entry(names[q as usize].clone()).or_default(), won);
                add(agg.seats.entry((names[q as usize].clone(), q)).or_default(), won);
                if !cfg.random_decks {
                    add(agg.decks.entry(dn[q as usize].clone()).or_default(), won);
                }
                if cfg.stats {
                    let mut seen: Vec<u16> = dk[q as usize].clone();
                    seen.sort_unstable();
                    seen.dedup();
                    for c in seen {
                        add(agg.in_deck.entry(c).or_default(), won);
                    }
                }
            }
            let mut logged = 0;
            if let Some(out) = log {
                let key = format!("fastsim:{s}");
                for q in 0..2u8 {
                    let r = std::mem::take(&mut *recs[q as usize].lock().unwrap());
                    for (mut raw, _) in to_raw(&key, q, r) {
                        if w == Some(q) {
                            raw.flags |= F_WON;
                        }
                        out.push(raw);
                        logged += 1;
                    }
                }
            }
            serde_json::json!({"seed": s, "key": format!("fastsim:{s}"), "bots": names, "decks": dn, "first": first,
                               "winner": w, "turns": turn, "lore": lore, "positions": logged})
        }
        Err(e) => {
            let msg = e
                .downcast_ref::<String>()
                .cloned()
                .or_else(|| e.downcast_ref::<&str>().map(|x| x.to_string()))
                .unwrap_or_else(|| "panic".into());
            agg.crashes.push((s, msg.clone()));
            serde_json::json!({"seed": s, "bots": names, "decks": dn, "first": first, "crash": msg})
        }
    }
}

fn pct(m: &[u64; 2]) -> String {
    if m[0] == 0 {
        return "-".into();
    }
    let p = m[1] as f64 / m[0] as f64;
    let se = (p * (1.0 - p) / m[0] as f64).sqrt() * 196.0;
    format!("{:5.1}% ± {:.1} ({} games)", p * 100.0, se, m[0])
}

fn csv_field(s: &str) -> String {
    if s.contains(',') || s.contains('"') {
        format!("\"{}\"", s.replace('"', "\"\""))
    } else {
        s.to_string()
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let get = |k: &str| args.iter().position(|a| a == k).and_then(|i| args.get(i + 1).cloned());
    let has = |k: &str| args.iter().any(|a| a == k);
    let games: u64 = get("--games").map(|x| x.parse().expect("--games")).unwrap_or(10000);
    let seed: u64 = get("--seed").map(|x| x.parse().expect("--seed")).unwrap_or(1);
    let threads: usize = get("--threads").map(|x| x.parse().expect("--threads")).unwrap_or(4).max(1);
    let min_plays: u64 = get("--min-plays").map(|x| x.parse().expect("--min-plays")).unwrap_or(20);
    let bots_arg = get("--bots").unwrap_or("random".into());
    let sep = if bots_arg.contains('|') { '|' } else { ',' };
    let bl: Vec<String> = bots_arg.split(sep).map(String::from).collect();
    let bots = [bl[0].clone(), bl.get(1).unwrap_or(&bl[0]).clone()];
    for b in bots.iter() {
        make_bot(b, 1); // fail fast on a bad name
    }
    let decks_arg = get("--decks").unwrap_or("random".into());
    // "random:POOL": random piles drawn only from the cards of that deck pool (e.g. random:s14)
    let (random_decks, card_pool) = match decks_arg.strip_prefix("random") {
        Some("") => (true, None),
        Some(rest) => (true, Some(rest.trim_start_matches(':').to_string())),
        None => (false, None),
    };
    let named = |spec: &str| deck_pool(spec);
    let decks = if random_decks { Vec::new() } else { named(&decks_arg) };
    for d in decks.iter() {
        deck(d).unwrap_or_else(|| panic!("unknown deck {d}"));
    }
    let include: Vec<u16> = get("--include")
        .map(|s| {
            s.split(',')
                .filter(|x| !x.is_empty())
                .map(|id| by_id(id).unwrap_or_else(|| panic!("unknown card {id}")).idx)
                .collect()
        })
        .unwrap_or_default();
    if !include.is_empty() && !random_decks {
        panic!("--include needs --decks random");
    }
    let matchup = has("--matchup");
    if matchup && decks.len() != 2 {
        panic!("--matchup needs exactly two named decks");
    }
    let pool: Vec<u16> = match &card_pool {
        None => db().cards.iter().filter(|c| !c.legacy).map(|c| c.idx).collect(),
        Some(spec) => {
            let mut v: Vec<u16> = named(spec).iter().flat_map(|d| deck(d).expect("unknown deck")).collect();
            v.sort_unstable();
            v.dedup();
            v
        }
    };
    let log_dir = get("--log").map(std::path::PathBuf::from);
    if let Some(d) = &log_dir {
        std::fs::create_dir_all(d).expect("--log DIR");
    }
    let log_every: u64 = get("--log-every").map(|x| x.parse().expect("--log-every")).unwrap_or(1).max(1);
    let per_shard: u64 = get("--per-shard").map(|x| x.parse().expect("--per-shard")).unwrap_or(500).max(1);
    let cfg = Arc::new(Cfg {
        bots,
        decks,
        random_decks,
        matchup,
        include,
        pool,
        seed,
        stats: !has("--no-stats"),
        log_every,
    });

    // engine panics are caught per game and reported in the summary; keep stderr quiet
    std::panic::set_hook(Box::new(|_| {}));

    let out = get("--out").map(|p| Arc::new(Mutex::new(std::io::BufWriter::new(std::fs::File::create(p).expect("--out")))));
    let next = Arc::new(AtomicUsize::new(0));
    let moves: Moves = Arc::new(Mutex::new(Vec::new()));
    let t0 = Instant::now();
    let handles: Vec<_> = (0..threads)
        .map(|w| {
            let (cfg, next, out, moves, log_dir) = (cfg.clone(), next.clone(), out.clone(), moves.clone(), log_dir.clone());
            std::thread::spawn(move || {
                stats::enable(cfg.stats);
                let mut agg = Agg::default();
                let mut buf: Vec<RawPos> = Vec::new();
                let (mut in_buf, mut shard) = (0u64, 0usize);
                let mut flush = |buf: &mut Vec<RawPos>, shard: &mut usize| {
                    if let (Some(d), false) = (&log_dir, buf.is_empty()) {
                        write_shard(&d.join(format!("f{}_w{w:02}_{:04}.bin.gz", cfg.seed, *shard)), buf);
                        buf.clear();
                        *shard += 1;
                    }
                };
                loop {
                    let i = next.fetch_add(1, Ordering::Relaxed) as u64;
                    if i >= games {
                        break;
                    }
                    let line = play(&cfg, i, &moves, &mut agg, log_dir.is_some().then_some(&mut buf));
                    if let Some(o) = &out {
                        writeln!(o.lock().unwrap(), "{line}").unwrap();
                    }
                    agg.positions += line["positions"].as_u64().unwrap_or(0);
                    in_buf += 1;
                    if in_buf >= per_shard {
                        flush(&mut buf, &mut shard);
                        in_buf = 0;
                    }
                }
                flush(&mut buf, &mut shard);
                (agg, stats::take())
            })
        })
        .collect();
    let mut agg = Agg::default();
    let mut counts: Vec<CardCount> = Vec::new();
    for h in handles {
        let (a, c) = h.join().expect("worker");
        agg.games += a.games;
        agg.turns += a.turns;
        agg.no_winner += a.no_winner;
        agg.first_wins += a.first_wins;
        for (k, v) in a.bots {
            let e = agg.bots.entry(k).or_default();
            e[0] += v[0];
            e[1] += v[1];
        }
        for (k, v) in a.seats {
            let e = agg.seats.entry(k).or_default();
            e[0] += v[0];
            e[1] += v[1];
        }
        for (k, v) in a.decks {
            let e = agg.decks.entry(k).or_default();
            e[0] += v[0];
            e[1] += v[1];
        }
        for (k, v) in a.in_deck {
            let e = agg.in_deck.entry(k).or_default();
            e[0] += v[0];
            e[1] += v[1];
        }
        agg.crashes.extend(a.crashes);
        agg.positions += a.positions;
        if counts.len() < c.len() {
            counts.resize(c.len(), CardCount::default());
        }
        for (a, b) in counts.iter_mut().zip(c.iter()) {
            for k in 0..N_HOOKS {
                a.fired[k] += b.fired[k];
                a.changed[k] += b.changed[k];
            }
        }
    }
    if let Some(o) = &out {
        o.lock().unwrap().flush().unwrap();
    }
    let secs = t0.elapsed().as_secs_f64();
    let n = agg.games + agg.crashes.len() as u64;

    println!(
        "{n} games in {secs:.2}s on {threads} thread(s) = {:.0} games/s; bots {} vs {}, decks {}",
        n as f64 / secs,
        cfg.bots[0],
        cfg.bots[1],
        decks_arg
    );
    if agg.games > 0 {
        println!(
            "avg {:.1} turns, first player won {:.1}%, {} with no winner (turn cap), {} crashed",
            agg.turns as f64 / agg.games as f64,
            agg.first_wins as f64 * 100.0 / agg.games as f64,
            agg.no_winner,
            agg.crashes.len()
        );
    }
    if let Some(d) = &log_dir {
        println!("logged {} training positions to {}", agg.positions, d.display());
    }
    if cfg.bots[0] != cfg.bots[1] {
        println!("\nwin rate by bot:");
        for (k, v) in agg.bots.iter() {
            println!("  {k:<24} {}", pct(v));
        }
        for ((k, q), v) in agg.seats.iter() {
            println!("  {k:<18} seat {q} {}", pct(v));
        }
    }
    if !agg.decks.is_empty() {
        println!("\nwin rate by deck:");
        let mut ds: Vec<_> = agg.decks.iter().collect();
        ds.sort_by(|a, b| (b.1[1] * a.1[0]).cmp(&(a.1[1] * b.1[0])));
        for (k, v) in ds {
            println!("  {k:<26} {}", pct(v));
        }
    }
    if !agg.crashes.is_empty() {
        println!("\ncrashes (seed: message), replay with --seed S --games 1 --threads 1:");
        for (s, m) in agg.crashes.iter().take(20) {
            println!("  {s}: {m}");
        }
    }
    if !cfg.stats {
        return;
    }

    let mv = moves.lock().unwrap();
    let get_mv = |i: u16| mv.get(i as usize).copied().unwrap_or([0; 4]);
    let get_ct = |i: u16| counts.get(i as usize).copied().unwrap_or_default();
    // "hooks": a triggered, activated or hand-written ability the counters can see; "static": only continuous
    // effects or keywords (never counted); "none"
    let kind = |i: u16| -> &'static str {
        if card(i).handwritten {
            return "hooks";
        }
        match generic::abil(i) {
            Some(a) if !a.by_trigger.is_empty() || !a.activated.is_empty() => "hooks",
            Some(_) => "static",
            None => "none",
        }
    };
    let unparsed = |i: u16| generic::abil(i).map(|a| a.unparsed.len()).unwrap_or(0);
    if let Some(path) = get("--cards") {
        let mut f = std::io::BufWriter::new(std::fs::File::create(&path).expect("--cards"));
        let mut head = String::from("id,name,version,type,ability_kind,unparsed,deck_games,deck_win_rate,played,quested,challenged,activated");
        for h in HOOK_NAMES {
            head += &format!(",{h}_fired,{h}_changed");
        }
        head += ",changed_total";
        writeln!(f, "{head}").unwrap();
        for c in db().cards.iter() {
            let dg = agg.in_deck.get(&c.idx).copied().unwrap_or([0, 0]);
            let m = get_mv(c.idx);
            let ct = get_ct(c.idx);
            if dg[0] == 0 && m == [0; 4] && ct.fired.iter().all(|&x| x == 0) {
                continue;
            }
            let wr = if dg[0] > 0 { format!("{:.4}", dg[1] as f64 / dg[0] as f64) } else { String::new() };
            let mut row = format!(
                "{},{},{},{:?},{},{},{},{},{},{},{},{}",
                c.id,
                csv_field(c.name),
                csv_field(c.version),
                c.ctype,
                kind(c.idx),
                unparsed(c.idx),
                dg[0],
                wr,
                m[0],
                m[1],
                m[2],
                m[3]
            );
            for k in 0..N_HOOKS {
                row += &format!(",{},{}", ct.fired[k], ct.changed[k]);
            }
            row += &format!(",{}", ct.changed.iter().sum::<u64>());
            writeln!(f, "{row}").unwrap();
        }
        println!("\nper-card report: {path}");
    }

    // coverage: cards with an ability that were played often and never changed the game while it ran
    let mut quiet: Vec<(u16, u64, u64)> = Vec::new();
    let (mut with_ab, mut played_enough, mut seen) = (0, 0, 0);
    for c in db().cards.iter() {
        if !agg.in_deck.contains_key(&c.idx) || kind(c.idx) != "hooks" {
            continue;
        }
        seen += 1;
        let m = get_mv(c.idx);
        let ct = get_ct(c.idx);
        with_ab += (ct.changed.iter().sum::<u64>() > 0) as u32;
        if m[0] >= min_plays {
            played_enough += 1;
            if ct.changed.iter().sum::<u64>() == 0 {
                quiet.push((c.idx, m[0], ct.fired.iter().sum()));
            }
        }
    }
    println!(
        "\nability coverage: {seen} cards with a triggered or activated ability were in a deck; {with_ab} changed the game at least once; \
         {played_enough} were played {min_plays}+ times, and {} of those never changed the game:",
        quiet.len()
    );
    quiet.sort_by_key(|x| std::cmp::Reverse(x.1));
    for (i, plays, fired) in quiet.iter().take(40) {
        let c = card(*i);
        let kind = match c.ctype {
            CardType::Action => "action",
            CardType::Item => "item",
            CardType::Location => "location",
            _ => "character",
        };
        println!("  {:<10} {} - {} ({kind}): played {plays}, hooks ran {fired}", c.id, c.name, c.version);
    }
    let n_unparsed = db().cards.iter().filter(|c| agg.in_deck.contains_key(&c.idx) && unparsed(c.idx) > 0).count();
    if quiet.len() > 40 {
        println!("  ... {} more in --cards", quiet.len() - 40);
    }
    if n_unparsed > 0 {
        println!("{n_unparsed} cards in the decks have ability text the parser left unparsed (column unparsed in --cards)");
    }
}
