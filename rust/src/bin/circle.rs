//! Circle of life, data step: the human-style bots (search optional) play each other on the Rust engine and every move
//! decision is written as a training row for the human move model, in the format `HumanNet.fit` trains on
//! (lorcana/humannet.py raw_rows): dense position features, one (kind, card, target, phi) row per legal non-ink
//! move, the index of the move played, plus who won. Train on it, put the new net back in the bots, play again.
//!
//! Usage: circle --out DIR [--secs 300] [--games N] [--seed 500000] [--threads 4]
//!               [--hero mooo] [--opps cody,matt] [--hero-deck <deck>] [--opp-decks proven|classic|a,b]
//!               [--record all|hero] [--events]
//! Bots are roster names (bot/roster.rs), so "mooo+search" or "mooo-mmsw2+search:depth=3" give the hero the search.
//!
//! Games: hero vs each opponent in turn, seats alternating, both decks drawn at random from the league pool (or the
//! hero always on --hero-deck). Stops at --games or when --secs have passed (games already started finish).
//! Writes DIR/games.jsonl (one line per game; with --events also every mulligan [seat, 0, "mull", hand, back],
//! move [seat, turn, kind, card, target, my lore, their lore, ink available] and card choice
//! [seat, turn, "choice", kind, card]) and DIR/decisions.jsonl.gz (one line per decision):
//!   {"s": game seed, "p": seat, "bot": mover, "opp": other bot, "deck", "opp_deck", "t": turn,
//!    "d": dense (encode.dense), "rows": [[kind index, card id|null, challenge target id|null, phi[37]], ...],
//!    "y": index of the move played, "r": 1 the mover won / 0 lost / 0.5 draw}
//! Load in Python: data = [(r["d"], [tuple(x) for x in r["rows"]], r["y"]) for r in rows] -> HumanNet.fit(data).
//! The move played is the bot's final move (hard rules, support plan and challenge-first included); inking and
//! one-option turns are not recorded.
use std::cell::RefCell;
use std::io::Write;
use std::rc::Rc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use flate2::write::GzEncoder;
use flate2::Compression;
use lorcana::bot::eval::evaluate;
use lorcana::bot::greedy::Greedy;
use lorcana::bot::roster;
use lorcana::bot::nets::{act_card, action_kind, dense, human_net, move_features};
use lorcana::cards::{deck, deck_pool};
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::rng::PyRandom;
use lorcana::{Action, Game, Uid};
use serde_json::{json, Value};

const POOL: [&str; 8] = [
    "porfiry", "porfiry-v1", "amber-steel-worlds", "circle-of-life-worlds", "detectives-worlds",
    "princess-aggro-worlds", "emerald-ruby-worlds", "emerald-amethyst-red",
];

fn r4(x: f64) -> Value {
    json!((x * 1e4).round() / 1e4)
}

/// (seat, turn, dense, rows, chosen index)
type Rec = (u8, i32, Value, Value, usize);

/// Wraps a bot and records each move it makes among 2+ legal non-ink moves.
struct Recorder {
    inner: Box<dyn Policy>,
    gr: Greedy,
    on: bool,
    buf: Rc<RefCell<Vec<Rec>>>,
    /// with --events: every move, mulligan and card choice, for deck analysis
    ev: Option<Rc<RefCell<Vec<Value>>>>,
}

impl Recorder {
    fn record(&self, g: &Game, p: u8, a: &Action) {
        if matches!(a, Action::Ink(_)) || g.active != p {
            return;
        }
        let full: Vec<Action> = g.legal_actions().into_iter().filter(|a| !matches!(a, Action::Ink(_))).collect();
        let Some(y) = full.iter().position(|b| b == a) else { return };
        if full.len() < 2 {
            return;
        }
        let gains: Option<Vec<f64>> = if human_net().no_gain {
            None
        } else {
            let base = evaluate(g, p);
            Some(full.iter().map(|a| if matches!(a, Action::End) { 0.0 } else { self.gr.score_action(g, p, a) - base }).collect())
        };
        let phis = move_features(g, p, &full, gains.as_deref());
        let id = |u: Uid| Value::from(g.c(u).d.id);
        let rows: Vec<Value> = full
            .iter()
            .zip(phis.iter())
            .map(|(a, phi)| {
                let c = act_card(a).map(id).unwrap_or(Value::Null);
                let t = match a {
                    Action::Challenge(_, t) => id(*t),
                    _ => Value::Null,
                };
                json!([action_kind(a), c, t, phi.iter().map(|&x| r4(x)).collect::<Vec<_>>()])
            })
            .collect();
        let d: Vec<Value> = dense(g, p).into_iter().map(r4).collect();
        self.buf.borrow_mut().push((p, g.turn, Value::from(d), Value::from(rows), y));
    }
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
        let back = self.inner.mulligan(g, p, hand);
        if let Some(ev) = &self.ev {
            let ids = |v: &[Uid]| v.iter().map(|&u| g.c(u).d.id).collect::<Vec<_>>();
            ev.borrow_mut().push(json!([p, 0, "mull", ids(hand), ids(&back)]));
        }
        back
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let i = self.inner.choose_action(g, p, actions);
        if let Some(ev) = &self.ev {
            // [seat, turn, kind, card, challenge target, my lore, their lore, ink available] before the move
            let a = &actions[i];
            let id = |u: Uid| Value::from(g.c(u).d.id);
            let t = match a {
                Action::Challenge(_, t) => id(*t),
                _ => Value::Null,
            };
            ev.borrow_mut().push(json!([p, g.turn, a.kind(), act_card(a).map(id).unwrap_or(Value::Null), t,
                g.pl(p).lore, g.pl(1 - p).lore, g.ink_available(p)]));
        }
        if self.on {
            self.record(g, p, &actions[i]);
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let r = self.inner.choose(g, p, kind, options, info);
        if let (Some(ev), Some(j)) = (&self.ev, r) {
            if let Some(Choice::Card(u)) = options.get(j) {
                ev.borrow_mut().push(json!([p, g.turn, "choice", kind, g.c(*u).d.id]));
            }
        }
        r
    }
}

struct Job {
    bots: [String; 2],
    hero: u8,
    seed: u64,
}

fn play(job: &Job, hero_deck: Option<&str>, opp_pool: Option<&[&'static str]>, record_all: bool, events: bool) -> (String, Vec<String>) {
    let s = job.seed;
    let mut rng = PyRandom::new(s * 7919 + 17);
    let pool: &[&str] = opp_pool.unwrap_or(&POOL);
    let mut decks = [*rng.choice(pool), *rng.choice(pool)];
    let first = rng.randbelow(2) as u8;
    if let Some(hd) = hero_deck {
        decks[job.hero as usize] = hd;
    }
    let buf: Rc<RefCell<Vec<Rec>>> = Rc::new(RefCell::new(vec![]));
    let ev: Option<Rc<RefCell<Vec<Value>>>> = if events { Some(Rc::new(RefCell::new(vec![]))) } else { None };
    let mk = |q: u8| -> Box<dyn Policy> {
        Box::new(Recorder {
            inner: roster::build(&job.bots[q as usize], s * 13 + 1 + q as u64).expect("unknown bot"),
            gr: Greedy::default(),
            on: record_all || q == job.hero,
            buf: buf.clone(),
            ev: ev.clone(),
        })
    };
    let (da, db) = (deck(decks[0]).expect("unknown deck"), deck(decks[1]).expect("unknown deck"));
    let mut g = Game::new([&da, &db], [mk(0), mk(1)], s, Some(first));
    g.reveal_colors = true;
    let w = g.play_game();
    let wv = serde_json::to_value(&w).unwrap_or(Value::Null);
    let won = |q: u8| -> f64 {
        match wv.as_i64() {
            Some(x) if x == q as i64 => 1.0,
            Some(_) => 0.0,
            None => 0.5,
        }
    };
    let n = buf.borrow().len();
    let lines = buf
        .borrow()
        .iter()
        .map(|(p, t, d, rows, y)| {
            let q = *p as usize;
            json!({"s": s, "p": p, "bot": job.bots[q], "opp": job.bots[1 - q], "deck": decks[q], "opp_deck": decks[1 - q],
                   "t": t, "d": d, "rows": rows, "y": y, "r": won(*p)})
            .to_string()
        })
        .collect();
    let mut game = json!({
        "bots": job.bots, "hero": job.hero, "decks": decks, "first": first, "winner": wv, "seed": s,
        "turns": g.turn, "lore": [g.players[0].lore, g.players[1].lore], "decisions": n,
        "mull": [g.players[0].mulligan_n, g.players[1].mulligan_n],
    });
    if let Some(ev) = &ev {
        game["events"] = Value::from(ev.borrow().clone());
    }
    (game.to_string(), lines)
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let get = |k: &str| args.iter().position(|a| a == k).map(|i| args[i + 1].clone());
    let out = get("--out").expect("--out DIR");
    let secs: f64 = get("--secs").map(|x| x.parse().unwrap()).unwrap_or(300.0);
    let max_games: usize = get("--games").map(|x| x.parse().unwrap()).unwrap_or(usize::MAX);
    let seed: u64 = get("--seed").map(|x| x.parse().unwrap()).unwrap_or(500000);
    let threads: usize = get("--threads").map(|x| x.parse().unwrap()).unwrap_or(4);
    let hero = get("--hero").unwrap_or("mooo".into());
    let opps: Vec<String> = get("--opps").unwrap_or("cody,matt".into()).split(',').map(|x| x.to_string()).collect();
    let hero_deck: Option<&'static str> = get("--hero-deck").map(|d| {
        let s: &'static str = Box::leak(d.into_boxed_str());
        deck(s).expect("unknown --hero-deck");
        s
    });
    // --opp-decks proven|classic|a,b: the pool both decks are drawn from (the hero's is then replaced by --hero-deck)
    let opp_pool: Option<Vec<&'static str>> = get("--opp-decks").map(|spec| {
        deck_pool(&spec)
            .into_iter()
            .map(|d| {
                deck(&d).expect("unknown deck in --opp-decks");
                &*Box::leak(d.into_boxed_str())
            })
            .collect()
    });
    let record_all = get("--record").map_or(true, |r| r != "hero");
    let events = args.iter().any(|a| a == "--events");

    for b in std::iter::once(&hero).chain(opps.iter()) {
        let sp = roster::resolve(b).unwrap_or_else(|e| panic!("{e}"));
        if let Some(sc) = &sp.search {
            eprintln!("{b}: search {}", serde_json::to_string(sc).unwrap());
        }
    }
    std::fs::create_dir_all(&out).unwrap();
    let games_f = Arc::new(Mutex::new(std::fs::File::create(format!("{out}/games.jsonl")).unwrap()));
    let dec_f = Arc::new(Mutex::new(GzEncoder::new(
        std::fs::File::create(format!("{out}/decisions.jsonl.gz")).unwrap(),
        Compression::fast(),
    )));
    let next = Arc::new(AtomicUsize::new(0));
    let done = Arc::new(AtomicUsize::new(0));
    let rows_n = Arc::new(AtomicUsize::new(0));
    let t0 = Instant::now();
    let deadline = t0 + Duration::from_secs_f64(secs);
    let hs: Vec<_> = (0..threads)
        .map(|_| {
            let (games_f, dec_f, next, done, rows_n, hero, opps) =
                (games_f.clone(), dec_f.clone(), next.clone(), done.clone(), rows_n.clone(), hero.clone(), opps.clone());
            let opp_pool = opp_pool.clone();
            std::thread::spawn(move || loop {
                if Instant::now() >= deadline {
                    break;
                }
                let k = next.fetch_add(1, Ordering::SeqCst);
                if k >= max_games {
                    break;
                }
                // hero vs each opponent in turn; the hero's seat alternates every full round of opponents
                let opp = &opps[k % opps.len()];
                let hs = ((k / opps.len()) % 2) as u8;
                let bots = if hs == 0 { [hero.clone(), opp.clone()] } else { [opp.clone(), hero.clone()] };
                let job = Job { bots, hero: hs, seed: seed + k as u64 };
                let (game, lines) = play(&job, hero_deck, opp_pool.as_deref(), record_all, events);
                {
                    let mut f = dec_f.lock().unwrap();
                    for l in &lines {
                        writeln!(f, "{l}").unwrap();
                    }
                }
                writeln!(games_f.lock().unwrap(), "{game}").unwrap();
                rows_n.fetch_add(lines.len(), Ordering::SeqCst);
                let d = done.fetch_add(1, Ordering::SeqCst) + 1;
                if d % 200 == 0 {
                    let el = t0.elapsed().as_secs_f64();
                    eprintln!("{d} games, {} rows, {el:.0}s, {:.1} games/s", rows_n.load(Ordering::SeqCst), d as f64 / el);
                }
            })
        })
        .collect();
    for h in hs {
        h.join().unwrap();
    }
    Arc::try_unwrap(dec_f).ok().unwrap().into_inner().unwrap().finish().unwrap();
    let el = t0.elapsed().as_secs_f64();
    let d = done.load(Ordering::SeqCst);
    eprintln!(
        "{d} games, {} decision rows in {el:.1}s on {threads} threads: {:.1} games/s",
        rows_n.load(Ordering::SeqCst),
        d as f64 / el
    );
}
