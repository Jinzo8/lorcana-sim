//! How the lore race and lethal calculator (bot/race.rs) does in bot games, before it plays: at every move of
//! every game it runs both the old lethal check (hardrules::lethal_quest, quests only) and race::find_lethal, and
//! at the start of every turn it records the race clock. Prints how often find_lethal finds a win the quest-only
//! check misses, whether the bot then won that turn anyway, the time each check takes, and how well the clock's
//! margin predicts the winner.
//!
//!   race_probe [--bot mooo] [--games 200] [--seed 1] [--threads N] [--budget 400] [--depth 4]

use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};
use std::time::Instant;

use lorcana::bot::hardrules;
use lorcana::bot::race::{self, LethalCfg};
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Action, Game, Uid};

const DECKS: [&str; 8] = [
    "porfiry",
    "porfiry-v1",
    "amber-steel-worlds",
    "circle-of-life-worlds",
    "detectives-worlds",
    "princess-aggro-worlds",
    "emerald-ruby-worlds",
    "emerald-amethyst-red",
];

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

#[derive(Default)]
struct Stats {
    decisions: u64,
    lq: u64,
    fl: u64,
    extra: Vec<(u8, i32, String)>,
    lq_ns: u128,
    fl_ns: u128,
    fl_max_ns: u128,
    /// (seat, turn, margin for seat)
    clocks: Vec<(u8, i32, i32, i32)>,
}

struct Probe {
    inner: Box<dyn Policy>,
    st: Arc<Mutex<Stats>>,
    cfg: LethalCfg,
    last_turn: i32,
}

impl Policy for Probe {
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
        if actions.len() > 1 {
            let t = Instant::now();
            let lq = hardrules::lethal_quest(g, p, actions);
            let t_lq = t.elapsed().as_nanos();
            let t = Instant::now();
            let fl = race::find_lethal(g, p, &self.cfg);
            let t_fl = t.elapsed().as_nanos();
            let mut st = self.st.lock().unwrap();
            st.decisions += 1;
            st.lq_ns += t_lq;
            st.fl_ns += t_fl;
            st.fl_max_ns = st.fl_max_ns.max(t_fl);
            if lq.is_some() {
                st.lq += 1;
            }
            if let Some(l) = &fl {
                st.fl += 1;
                if lq.is_none() {
                    let s: Vec<String> = l.iter().map(|a| a.fmt()).collect();
                    st.extra.push((p, g.turn, s.join("; ")));
                }
            }
            if self.last_turn != g.turn {
                self.last_turn = g.turn;
                let r = race::clock(g, p);
                st.clocks.push((p, g.turn, r.margin(p), r.lore[p as usize] - r.lore[1 - p as usize]));
            }
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let bot = arg(&args, "--bot").unwrap_or("mooo").to_string();
    let games: u64 = arg(&args, "--games").map_or(200, |x| x.parse().unwrap());
    let seed0: u64 = arg(&args, "--seed").map_or(1, |x| x.parse().unwrap());
    let threads: usize = arg(&args, "--threads").map(|x| x.parse().unwrap()).unwrap_or(4);
    let mut cfg = LethalCfg::default();
    if let Some(b) = arg(&args, "--budget") {
        cfg.budget = b.parse().unwrap();
    }
    if let Some(b) = arg(&args, "--depth") {
        cfg.depth = b.parse().unwrap();
    }
    if let Some(b) = arg(&args, "--per-card") {
        cfg.per_card = b.parse().unwrap();
    }
    let mut pairs: Vec<(&str, &str)> = vec![];
    for i in 0..DECKS.len() {
        for j in i..DECKS.len() {
            pairs.push((DECKS[i], DECKS[j]));
        }
    }
    let next = Arc::new(Mutex::new(0u64));
    // per game: (stats, winner, last turn)
    let out: Arc<Mutex<Vec<(Stats, Option<u8>, i32)>>> = Arc::new(Mutex::new(vec![]));
    let t0 = Instant::now();
    let ws: Vec<_> = (0..threads)
        .map(|_| {
            let (next, out, bot, pairs) = (next.clone(), out.clone(), bot.clone(), pairs.clone());
            std::thread::spawn(move || loop {
                let gi = {
                    let mut n = next.lock().unwrap();
                    *n += 1;
                    *n - 1
                };
                if gi >= games {
                    break;
                }
                let s = seed0 + gi;
                let (da, db) = pairs[gi as usize % pairs.len()];
                let st = Arc::new(Mutex::new(Stats::default()));
                let mk = |k: u64| -> Box<dyn Policy> {
                    Box::new(Probe { inner: roster::build(&bot, s * 13 + k).unwrap(), st: st.clone(), cfg, last_turn: -1 })
                };
                let mut g = Game::new([&deck(da).unwrap(), &deck(db).unwrap()], [mk(1), mk(2)], s, Some((gi % 2) as u8));
                let w = g.play_game();
                drop(g);
                let st = Arc::try_unwrap(st).ok().unwrap().into_inner().unwrap();
                out.lock().unwrap().push((st, w, 0));
            })
        })
        .collect();
    for w in ws {
        w.join().unwrap();
    }
    let out = out.lock().unwrap();
    let (mut dec, mut lq, mut fl, mut lq_ns, mut fl_ns, mut fl_max) = (0u64, 0u64, 0u64, 0u128, 0u128, 0u128);
    let (mut extra, mut extra_won, mut extra_lost) = (0, 0, 0);
    // margin bucket -> (n, wins)
    let mut buckets: BTreeMap<i32, (u64, u64)> = BTreeMap::new();
    let mut lead: BTreeMap<i32, (u64, u64)> = BTreeMap::new();
    for (st, w, _) in out.iter() {
        dec += st.decisions;
        lq += st.lq;
        fl += st.fl;
        lq_ns += st.lq_ns;
        fl_ns += st.fl_ns;
        fl_max = fl_max.max(st.fl_max_ns);
        // one extra per (seat, turn)
        let mut seen = std::collections::HashSet::new();
        for (p, t, line) in &st.extra {
            if !seen.insert((*p, *t)) {
                continue;
            }
            extra += 1;
            if *w == Some(*p) {
                extra_won += 1;
            } else {
                extra_lost += 1;
                if extra_lost <= 12 {
                    println!("  missed-and-lost: seat {p} turn {t}: {line}");
                }
            }
        }
        for &(p, _t, m, l) in &st.clocks {
            let b = m.clamp(-6, 6);
            let e = buckets.entry(b).or_default();
            e.0 += 1;
            e.1 += (*w == Some(p)) as u64;
            let e = lead.entry((l / 3).clamp(-4, 4)).or_default();
            e.0 += 1;
            e.1 += (*w == Some(p)) as u64;
        }
    }
    println!("bot={bot} games={games} seed={seed0} cfg={cfg:?} ({:.0}s)", t0.elapsed().as_secs_f64());
    println!(
        "decisions {dec}: lethal_quest found {lq}, find_lethal found {fl}; turns where only find_lethal finds a win: {extra} (game won {extra_won}, lost {extra_lost})"
    );
    println!(
        "time per decision: lethal_quest {:.1} us, find_lethal {:.1} us (max {:.1} ms)",
        lq_ns as f64 / dec as f64 / 1e3,
        fl_ns as f64 / dec as f64 / 1e3,
        fl_max as f64 / 1e6
    );
    println!("race margin (half-turns ahead, at turn start) -> share of games won:");
    for (b, (n, wn)) in &buckets {
        println!("  {b:+3}: {:5.1}%  (n={n})", 100.0 * *wn as f64 / *n as f64);
    }
    println!("lore lead /3 -> share won:");
    for (b, (n, wn)) in &lead {
        println!("  {b:+3}: {:5.1}%  (n={n})", 100.0 * *wn as f64 / *n as f64);
    }
}
