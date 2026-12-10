//! A best-of-3 league of named bots, each on its own deck, on the Rust engine.
//!
//! Every pair of entrants plays `--rounds` Bo3 matches (round robin, so 6 entrants and 1 round = 15 matches).
//! Game 1: the player going first is a seeded coin flip; games 2 and 3: the loser of the previous game goes first
//! (match.py --loser-first). A drawn game (no winner) is replayed, up to 5 games a match; a match still level after
//! that is a draw. Each player keeps the same deck all match.
//!
//! The default entrants (2026-12-10, Hayden's league): STARSCREEN, KRISTON, MOOO and ZACH use the v5 human move model
//! (the policy model) and search, with the value model (src/value) judging the rollout leaves; CODY uses only the
//! policy model and MATT only the value model, neither searches. Inking, effect choices and mulligans stay each
//! bot's own (greedy keep values, the human mulligan model).
//!
//!   STARSCREEN  MOOO's instincts + search, leaf = value model + fundamentals position score   emerald-ruby-worlds
//!   KRISTON     MOOO + start-of-turn principles + search (leaf = value model)                circle-of-life-worlds
//!   MOOO        MOOO + search (roster default, leaf = value model)                           amethyst-ruby
//!   ZACH        MOOO + ZACH's wider search (96 rollouts, 6 candidates; leaf = value model)  amethyst-steel-ccq
//!   CODY        CODY: policy model only (no value model, no search)                          princess-aggro-worlds
//!   MATT        MATT: value model only: each move scored by the value model's change in win  amber-steel-worlds
//!               logit after it (x --value, at MATT's temperature 0.5), no policy model, no search
//!
//! Usage: bo3_league [--rounds 1] [--seed 500000] [--threads 4] [--out games.jsonl] [--entries entries.json]
//!                   [--value 1.0] [--max-turns 0] [--focus NAME]
//! --entries: a JSON list of {"name": .., "bot": <roster name, with search switch>, "deck": .., "value": w} to
//! replace the defaults. --value sets MATT's value weight (default 4).
//! Writes one JSON line per game (to --out or stdout) and the standings to stderr.
//!
//! --double-elim with 8 entrants: W1 1v8, 4v5, 2v7, 3v6; semis; final. Losers: L1 the W1 losers of each half,
//! L2 the L1 winners v the semi loser of the other half, L3, then the losers' final v the winners' final loser;
//! grand final with reset. Placings 1, 2, 3, 4, 5-6, 7-8. Rounds that don't depend on each other run together.
//!
//! --double-elim: instead of the round robin, a 6-entrant double-elimination bracket of Bo3 matches, seeded in
//! --entries order (seed 1 first). Winners: R1 3v6, 4v5; semis 1 v (4/5), 2 v (3/6); final. Losers: R1 the semi
//! losers v the R1 losers (crossed to avoid rematches), R2, then the losers' final v the winners' final loser.
//! Grand final: winners' champion v losers' champion, with a reset match if the losers' champion wins it (a bot is
//! out after two match losses). The matches of a round run in parallel (one thread each). A drawn match (level
//! after 5 games) goes to the higher seed.
use std::collections::BTreeMap;
use std::io::Write;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::Action;
use std::cell::RefCell;
use std::rc::Rc;
use lorcana::rng::PyRandom;
use lorcana::Game;
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
struct Entry {
    name: String,
    bot: String,
    deck: String,
    /// value-nudge weight (HumanPolicy `value`), for the bots that don't search
    #[serde(default)]
    value: f64,
    /// false: no human move model, moves picked by the value model alone
    #[serde(default = "yes")]
    policy: bool,
    /// KRISTON's start-of-turn principles weight (BotConfig `principles`); None = the bot's own
    #[serde(default, skip_serializing_if = "Option::is_none")]
    principles: Option<f64>,
}

fn yes() -> bool {
    true
}

fn defaults(vw: f64) -> Vec<Entry> {
    let e = |name: &str, bot: &str, deck: &str, value: f64| Entry { name: name.into(), bot: bot.into(), deck: deck.into(), value, policy: true, principles: None };
    vec![
        e("STARSCREEN", "starscreen", "emerald-ruby-worlds", 0.0),
        e("KRISTON", "kriston+search:leaf=value", "circle-of-life-worlds", 0.0),
        e("MOOO", "mooo+search:leaf=value", "amethyst-ruby", 0.0),
        e("ZACH", "zach+search:leaf=value", "amethyst-steel-ccq", 0.0),
        e("CODY", "cody", "princess-aggro-worlds", 0.0),
        Entry { policy: false, ..e("MATT", "matt", "amber-steel-worlds", vw) },
    ]
}

fn build(e: &Entry, seed: u64) -> Box<dyn Policy> {
    let mut s = roster::resolve(&e.bot).unwrap_or_else(|x| panic!("{}: {x}", e.name));
    s.cfg.value = e.value;
    s.cfg.policy = e.policy;
    if let Some(w) = e.principles {
        s.cfg.principles = w;
    }
    roster::build_spec(&s, seed)
}

/// Per-seat counts of chosen moves (for the play-pattern report): quests, Leviathan plays, Malicious plays,
/// Wither plays, Wither played on a turn after Malicious was played that turn, Retro Evolution Device uses.
#[derive(Default, Clone, Serialize)]
struct Tally {
    quest: u32,
    leviathan: u32,
    malicious: u32,
    wither: u32,
    wither_after_malicious: u32,
    red: u32,
    challenge: u32,
    ink: u32,
    /// characters played (play or shift)
    chars: u32,
    /// our own turn number of the first quest (0 = never)
    first_quest: i32,
    /// our lore and the opponent's lore at the start of each of our turns
    lore_by_turn: Vec<[i32; 2]>,
    /// our own turn number when each Leviathan reached play, and opposing characters gone between our previous
    /// decision and the first decision with it in play (the wipe)
    levi_turns: Vec<i32>,
    levi_wipe: Vec<i32>,
    olaf: u32,
    strange: u32,
    /// at the start of each of our turns: L = Leviathan in hand, l = Olaf in hand, O = Olaf in play,
    /// D = Retro Evolution Device in play (ready), d = Device in hand; then the ink we have
    turn_state: Vec<String>,
    /// our turns on which the Device was used
    red_turns: Vec<i32>,
    #[serde(skip)]
    last_opp: i32,
    /// The Leviathans seen in our play area (however they got there, e.g. via Retro Evolution Device)
    leviathan_in_play: u32,
    #[serde(skip)]
    mal_turn: i32,
    #[serde(skip)]
    levi_seen: Vec<lorcana::Uid>,
}

struct Counting {
    inner: Box<dyn Policy>,
    t: Rc<RefCell<Tally>>,
}

impl Policy for Counting {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[lorcana::Uid]) -> Vec<lorcana::Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let i = self.inner.choose_action(g, p, actions);
        let name = |u: lorcana::Uid| g.c(u).d.name;
        let mut t = self.t.borrow_mut();
        let pl = &g.players[p as usize];
        if t.lore_by_turn.len() < pl.turns_taken as usize {
            t.lore_by_turn.push([pl.lore, g.players[1 - p as usize].lore]);
            let has = |zone: &Vec<lorcana::Uid>, n: &str, ready: bool| zone.iter().any(|&x| g.c(x).d.name == n && (!ready || !g.c(x).exerted));
            let mut f = String::new();
            for (ok, ch) in [
                (has(&pl.hand, "The Leviathan", false), 'L'),
                (has(&pl.hand, "Olaf", false), 'l'),
                (has(&pl.play, "Olaf", false), 'O'),
                (has(&pl.play, "Retro Evolution Device", true), 'D'),
                (has(&pl.hand, "Retro Evolution Device", false), 'd'),
            ] {
                if ok {
                    f.push(ch);
                }
            }
            f.push_str(&format!(" {}", pl.inkwell.len()));
            t.turn_state.push(f);
        }
        match &actions[i] {
            Action::Challenge(..) => t.challenge += 1,
            Action::Ink(_) => t.ink += 1,
            Action::Quest(_) if t.first_quest == 0 => t.first_quest = pl.turns_taken as i32,
            Action::Play(u) | Action::Shift(u, _, _) if g.c(*u).d.is_char() => t.chars += 1,
            _ => {}
        }
        for &u in &g.players[p as usize].play {
            if name(u).starts_with("The Leviathan") && !t.levi_seen.contains(&u) {
                t.levi_seen.push(u);
                t.leviathan_in_play += 1;
                let opp_now = g.players[1 - p as usize].play.iter().filter(|&&x| g.c(x).d.is_char()).count() as i32;
                let w = t.last_opp - opp_now;
                t.levi_turns.push(pl.turns_taken as i32);
                t.levi_wipe.push(w);
            }
        }
        t.last_opp = g.players[1 - p as usize].play.iter().filter(|&&x| g.c(x).d.is_char()).count() as i32;
        let card = match &actions[i] {
            Action::Quest(_) => {
                t.quest += 1;
                None
            }
            Action::Play(u) | Action::Shift(u, _, _) | Action::Sing(u, _) => Some(name(*u)),
            Action::Ability(u, _, _) | Action::GenAbility(u, _) => {
                if name(*u).starts_with("Retro Evolution Device") {
                    t.red += 1;
                    let tt = g.players[p as usize].turns_taken as i32;
                    t.red_turns.push(tt);
                }
                None
            }
            _ => None,
        };
        if let Some(n) = card {
            if n.starts_with("The Leviathan") {
                t.leviathan += 1;
            } else if n.starts_with("Malicious, Mean, and Scary") {
                t.malicious += 1;
                t.mal_turn = g.turn;
            } else if n == "Olaf" {
                t.olaf += 1;
            } else if n.starts_with("Strange Things") {
                t.strange += 1;
            } else if n.starts_with("To Wither a Flower") {
                t.wither += 1;
                if t.mal_turn == g.turn {
                    t.wither_after_malicious += 1;
                }
            }
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<lorcana::Uid>) -> bool {
        self.inner.decide(g, p, kind, default, uid)
    }
    fn last_ask(&self) -> Option<usize> {
        self.inner.last_ask()
    }
    fn options_shrunk(&mut self, asks: &[usize], len: usize) {
        self.inner.options_shrunk(asks, len)
    }
}

/// One game: (winner seat or None, turns, lore, mulligans, move counts)
fn game(es: [&Entry; 2], first: u8, s: u64) -> (Option<u8>, i32, [i32; 2], [usize; 2], [Tally; 2]) {
    let ts = [Rc::new(RefCell::new(Tally::default())), Rc::new(RefCell::new(Tally::default()))];
    let pols: [Box<dyn Policy>; 2] = [
        Box::new(Counting { inner: build(es[0], s * 13 + 1), t: ts[0].clone() }),
        Box::new(Counting { inner: build(es[1], s * 13 + 2), t: ts[1].clone() }),
    ];
    let (da, db) = (deck(&es[0].deck).unwrap(), deck(&es[1].deck).unwrap());
    let mut g = Game::new([&da, &db], pols, s, Some(first));
    let w = g.play_game();
    let turns_lore = (g.turn, [g.players[0].lore, g.players[1].lore], [g.players[0].mulligan_n as usize, g.players[1].mulligan_n as usize]);
    drop(g);
    let tally = [ts[0].borrow().clone(), ts[1].borrow().clone()];
    (w, turns_lore.0, turns_lore.1, turns_lore.2, tally)
}

/// A Bo3 match between entrants a and b (seat 0 = a in every game). Returns the game lines and the match winner
/// (0 = a, 1 = b, None = draw).
fn play_match(m: usize, a: &Entry, b: &Entry, seed: u64) -> (Vec<serde_json::Value>, Option<u8>, [u32; 2]) {
    let mut rng = PyRandom::new(seed * 31 + 7);
    let mut first = rng.randbelow(2) as u8;
    let mut wins = [0u32; 2];
    let mut lines = vec![];
    for k in 0..5u64 {
        if wins[0] == 2 || wins[1] == 2 {
            break;
        }
        let s = seed * 10 + k;
        let t0 = Instant::now();
        let gfirst = first;
        let (w, turns, lore, mull, tally) = game([a, b], first, s);
        if let Some(x) = w {
            wins[x as usize] += 1;
            first = 1 - x; // the loser goes first
        }
        lines.push(serde_json::json!({
            "match": m, "game": k + 1, "players": [a.name, b.name], "decks": [a.deck, b.deck], "first": if gfirst == 0 { a.name.clone() } else { b.name.clone() },
            "winner": w.map(|x| if x == 0 { a.name.clone() } else { b.name.clone() }),
            "turns": turns, "lore": lore, "mull": mull, "seed": s, "secs": (t0.elapsed().as_secs_f64() * 10.0).round() / 10.0,
            "moves": tally,
        }));
    }
    let mw = if wins[0] > wins[1] { Some(0) } else if wins[1] > wins[0] { Some(1) } else { None };
    (lines, mw, wins)
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let get = |k: &str| args.iter().position(|a| a == k).map(|i| args[i + 1].clone());
    let rounds: usize = get("--rounds").map(|x| x.parse().unwrap()).unwrap_or(1);
    let seed: u64 = get("--seed").map(|x| x.parse().unwrap()).unwrap_or(500_000);
    let threads: usize = get("--threads").map(|x| x.parse().unwrap()).unwrap_or(4);
    let vw: f64 = get("--value").map(|x| x.parse().unwrap()).unwrap_or(4.0);
    let entries: Vec<Entry> = match get("--entries") {
        Some(f) => serde_json::from_str(&std::fs::read_to_string(f).unwrap()).expect("bad --entries"),
        None => defaults(vw),
    };
    for e in &entries {
        roster::resolve(&e.bot).unwrap_or_else(|x| panic!("{}: {x}", e.name));
        deck(&e.deck).unwrap_or_else(|| panic!("{}: unknown deck {}", e.name, e.deck));
        eprintln!("{:<11} {:<28} {:<24} value {} policy {}", e.name, e.bot, e.deck, e.value, e.policy);
    }
    if args.iter().any(|a| a == "--double-elim") {
        double_elim(&entries, seed, get("--out"));
        return;
    }
    // --focus NAME: only the pairs with that entrant in them
    let focus = get("--focus");
    let mut jobs: Vec<(usize, usize, usize, u64)> = vec![];
    let mut m = 0;
    // --ab LEAF (e.g. value@results/value-model/value_model_v2.json): a seed-paired A/B test of a search leaf instead
    // of a league. Every entrant gets a twin "NAME*" whose search uses LEAF; each pair of decks (and each deck against
    // itself) plays twice on the same seed: A* vs B, then A vs B*. Entrants without search are left out.
    let mut entries = entries;
    let ab = get("--ab");
    if let Some(leaf) = &ab {
        let base: Vec<Entry> = entries.iter().filter(|e| roster::resolve(&e.bot).map_or(false, |s| s.search.is_some())).cloned().collect();
        let n = base.len();
        let mut twins = base.clone();
        for e in twins.iter_mut() {
            e.name = format!("{}*", e.name);
            e.bot = if e.bot.contains("+search:") {
                format!("{},leaf={leaf}", e.bot)
            } else if e.bot.contains("+search") {
                format!("{}:leaf={leaf}", e.bot)
            } else {
                format!("{}+search:leaf={leaf}", e.bot)
            };
            roster::resolve(&e.bot).unwrap_or_else(|x| panic!("{}: {x}", e.name));
        }
        entries = base.into_iter().chain(twins).collect();
        for r in 0..rounds {
            for i in 0..n {
                for j in i..n {
                    let s = seed + m as u64;
                    let (x, y) = if r % 2 == 0 { (i, j) } else { (j, i) };
                    jobs.push((m, x + n, y, s));
                    jobs.push((m + 1, x, y + n, s));
                    m += 2;
                }
            }
        }
    }
    for r in 0..(if ab.is_some() { 0 } else { rounds }) {
        for i in 0..entries.len() {
            for j in i + 1..entries.len() {
                if let Some(f) = &focus {
                    if &entries[i].name != f && &entries[j].name != f {
                        continue;
                    }
                }
                // alternate the seats between rounds
                let (a, b) = if r % 2 == 0 { (i, j) } else { (j, i) };
                jobs.push((m, a, b, seed + m as u64));
                m += 1;
            }
        }
    }
    let total = jobs.len();
    let (jobs, entries) = (Arc::new(jobs), Arc::new(entries));
    let next = Arc::new(AtomicUsize::new(0));
    let done = Arc::new(AtomicUsize::new(0));
    let results: Arc<Mutex<Vec<(usize, usize, Option<u8>, [u32; 2])>>> = Arc::new(Mutex::new(vec![]));
    let out: Arc<Mutex<Box<dyn Write + Send>>> = Arc::new(Mutex::new(match get("--out") {
        Some(f) => Box::new(std::fs::File::create(f).unwrap()),
        None => Box::new(std::io::stdout()),
    }));
    let t0 = Instant::now();
    let hs: Vec<_> = (0..threads.max(1))
        .map(|_| {
            let (jobs, entries, next, done, results, out) =
                (jobs.clone(), entries.clone(), next.clone(), done.clone(), results.clone(), out.clone());
            std::thread::spawn(move || loop {
                let k = next.fetch_add(1, Ordering::SeqCst);
                if k >= jobs.len() {
                    break;
                }
                let (m, a, b, s) = jobs[k];
                let (lines, mw, wins) = play_match(m, &entries[a], &entries[b], s);
                {
                    let mut o = out.lock().unwrap();
                    for l in &lines {
                        writeln!(o, "{l}").unwrap();
                    }
                    o.flush().unwrap();
                }
                results.lock().unwrap().push((a, b, mw, wins));
                let d = done.fetch_add(1, Ordering::SeqCst) + 1;
                let winner = match mw {
                    Some(0) => entries[a].name.as_str(),
                    Some(_) => entries[b].name.as_str(),
                    None => "draw",
                };
                eprintln!(
                    "[{d}/{total} {:.0}s] {} vs {}: {}-{} ({winner})",
                    t0.elapsed().as_secs_f64(),
                    entries[a].name,
                    entries[b].name,
                    wins[0],
                    wins[1]
                );
            })
        })
        .collect();
    for h in hs {
        h.join().unwrap();
    }
    // standings: match points 3 / 1 / 0, then game difference
    let n = entries.len();
    let mut st: Vec<[i64; 6]> = vec![[0; 6]; n]; // mw, md, ml, gw, gl, pts
    let mut h2h: BTreeMap<(usize, usize), (u32, u32)> = BTreeMap::new();
    for &(a, b, mw, wins) in results.lock().unwrap().iter() {
        st[a][3] += wins[0] as i64;
        st[a][4] += wins[1] as i64;
        st[b][3] += wins[1] as i64;
        st[b][4] += wins[0] as i64;
        match mw {
            Some(0) => {
                st[a][0] += 1;
                st[b][2] += 1;
            }
            Some(_) => {
                st[b][0] += 1;
                st[a][2] += 1;
            }
            None => {
                st[a][1] += 1;
                st[b][1] += 1;
            }
        }
        let e = h2h.entry((a.min(b), a.max(b))).or_default();
        if a < b {
            e.0 += wins[0];
            e.1 += wins[1];
        } else {
            e.0 += wins[1];
            e.1 += wins[0];
        }
    }
    for s in st.iter_mut() {
        s[5] = 3 * s[0] + s[1];
    }
    let mut order: Vec<usize> = (0..n).collect();
    order.sort_by_key(|&i| (-st[i][5], -(st[i][3] - st[i][4]), -st[i][3]));
    eprintln!("\n{} matches in {:.1}s on {} threads\n", total, t0.elapsed().as_secs_f64(), threads);
    eprintln!("{:<3} {:<11} {:<24} {:>5} {:>7} {:>7}", "#", "bot", "deck", "pts", "matches", "games");
    for (r, &i) in order.iter().enumerate() {
        let s = st[i];
        eprintln!(
            "{:<3} {:<11} {:<24} {:>5} {:>7} {:>7}",
            r + 1,
            entries[i].name,
            entries[i].deck,
            s[5],
            format!("{}-{}-{}", s[0], s[1], s[2]),
            format!("{}-{}", s[3], s[4])
        );
    }
    eprintln!("\ngames won, row vs column:");
    eprint!("{:<11}", "");
    for &j in &order {
        eprint!(" {:>10}", entries[j].name);
    }
    eprintln!();
    for &i in &order {
        eprint!("{:<11}", entries[i].name);
        for &j in &order {
            if i == j {
                eprint!(" {:>10}", "-");
                continue;
            }
            let (w, l) = h2h.get(&(i.min(j), i.max(j))).map(|&(x, y)| if i < j { (x, y) } else { (y, x) }).unwrap_or((0, 0));
            eprint!(" {:>10}", format!("{w}-{l}"));
        }
        eprintln!();
    }
}

/// The double-elimination bracket (see the module doc). Seeds are indexes into `es` (0 = seed 1).
fn double_elim(es: &[Entry], seed: u64, out: Option<String>) {
    assert!(es.len() == 6 || es.len() == 8, "--double-elim needs 6 or 8 entrants");
    let out: Arc<Mutex<Box<dyn Write + Send>>> = Arc::new(Mutex::new(match out {
        Some(f) => Box::new(std::fs::File::create(f).unwrap()),
        None => Box::new(std::io::stdout()),
    }));
    let t0 = Instant::now();
    let mut m = 0usize;
    // one round: (label, a, b) matches in parallel; returns (winner, loser) per match; a = the higher seed
    let mut round = |ms: Vec<(&str, usize, usize)>| -> Vec<(usize, usize)> {
        let hs: Vec<_> = ms
            .iter()
            .map(|&(label, a, b)| {
                let (a, b) = (a.min(b), a.max(b));
                let (ea, eb) = (es[a].clone(), es[b].clone());
                let s = seed + m as u64;
                let mi = m;
                m += 1;
                let out = out.clone();
                let label = label.to_string();
                std::thread::spawn(move || {
                    let (mut lines, mw, wins) = play_match(mi, &ea, &eb, s);
                    {
                        let mut o = out.lock().unwrap();
                        for l in lines.iter_mut() {
                            l["round"] = serde_json::json!(label);
                            writeln!(o, "{l}").unwrap();
                        }
                        o.flush().unwrap();
                    }
                    let (w, l) = if mw == Some(1) { (b, a) } else { (a, b) };
                    let games: Vec<String> = lines
                        .iter()
                        .map(|l| format!("{} ({} first, {} turns)", l["winner"].as_str().unwrap_or("draw"), l["first"].as_str().unwrap_or(""), l["turns"]))
                        .collect();
                    eprintln!(
                        "[{:.0}s] {label}: ({}) {} {}-{} {} ({}) -> {}   games: {}",
                        t0.elapsed().as_secs_f64(),
                        a + 1,
                        ea.name,
                        wins[0],
                        wins[1],
                        eb.name,
                        b + 1,
                        if w == a { &ea.name } else { &eb.name },
                        games.join("; ")
                    );
                    (w, l)
                })
            })
            .collect();
        hs.into_iter().map(|h| h.join().unwrap()).collect()
    };
    let n = |i: usize| es[i].name.clone();
    if es.len() == 8 {
        eprintln!("seeds: {}", (0..8).map(|i| format!("{} {}", i + 1, n(i))).collect::<Vec<_>>().join(", "));
        let w1 = round(vec![("W1 1v8", 0, 7), ("W1 4v5", 3, 4), ("W1 2v7", 1, 6), ("W1 3v6", 2, 5)]);
        // winners' semis and losers' R1 (the W1 losers, same half of the bracket) together
        let r = round(vec![
            ("W semi 1", w1[0].0, w1[1].0), ("W semi 2", w1[2].0, w1[3].0),
            ("L1 a", w1[0].1, w1[1].1), ("L1 b", w1[2].1, w1[3].1),
        ]);
        let (sf, l1) = (r[..2].to_vec(), r[2..].to_vec());
        // winners' final and losers' R2: the L1 winners meet the semi loser of the other half (no rematches)
        let r = round(vec![("W final", sf[0].0, sf[1].0), ("L2 a", l1[0].0, sf[1].1), ("L2 b", l1[1].0, sf[0].1)]);
        let (wf, l2) = (r[0], r[1..].to_vec());
        let l3 = round(vec![("L3", l2[0].0, l2[1].0)]);
        let lf = round(vec![("L final", l3[0].0, wf.1)]);
        let (wchamp, lchamp) = (wf.0, lf[0].0);
        let gf = round(vec![("Grand final", wchamp, lchamp)]);
        let champ = if gf[0].0 == wchamp { wchamp } else { round(vec![("Grand final reset", wchamp, lchamp)])[0].0 };
        let second = if champ == wchamp { lchamp } else { wchamp };
        eprintln!("\n{} matches in {:.1}s\n", m, t0.elapsed().as_secs_f64());
        eprintln!("1   {}", n(champ));
        eprintln!("2   {}", n(second));
        eprintln!("3   {}", n(lf[0].1));
        eprintln!("4   {}", n(l3[0].1));
        eprintln!("5-6 {}, {}", n(l2[0].1), n(l2[1].1));
        eprintln!("7-8 {}, {}", n(l1[0].1), n(l1[1].1));
        return;
    }
    eprintln!("seeds: {}", (0..6).map(|i| format!("{} {}", i + 1, n(i))).collect::<Vec<_>>().join(", "));
    let r1 = round(vec![("W1 3v6", 2, 5), ("W1 4v5", 3, 4)]);
    let sf = round(vec![("W semi 1", 0, r1[1].0), ("W semi 2", 1, r1[0].0)]);
    // losers' R1 crossed: semi-1 loser meets the loser of the R1 match that didn't feed semi 1
    let (lr1, wf) = {
        let r = round(vec![
            ("L1 a", sf[0].1, r1[0].1),
            ("L1 b", sf[1].1, r1[1].1),
            ("W final", sf[0].0, sf[1].0),
        ]);
        (vec![r[0], r[1]], r[2])
    };
    let lr2 = round(vec![("L2", lr1[0].0, lr1[1].0)]);
    let lf = round(vec![("L final", lr2[0].0, wf.1)]);
    let (wchamp, lchamp) = (wf.0, lf[0].0);
    let gf = round(vec![("Grand final", wchamp, lchamp)]);
    let champ = if gf[0].0 == wchamp {
        wchamp
    } else {
        round(vec![("Grand final reset", wchamp, lchamp)])[0].0
    };
    // final placings: 1 champ, 2 the other finalist, 3 losers' final loser, 4 L2 loser, 5-6 losers' R1 losers
    let second = if champ == wchamp { lchamp } else { wchamp };
    eprintln!("\n{} matches in {:.1}s\n", m, t0.elapsed().as_secs_f64());
    eprintln!("1   {}", n(champ));
    eprintln!("2   {}", n(second));
    eprintln!("3   {}", n(lf[0].1));
    eprintln!("4   {}", n(lr2[0].1));
    eprintln!("5-6 {}, {}", n(lr1[0].1), n(lr1[1].1));
}
