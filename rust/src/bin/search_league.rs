//! The look-ahead search (bot/search.rs) against the human-style bots, over the bot league's deck pairings.
//!
//!   search_league [--player mooo+search] [--opp cody,matt,mooo] [--games 72] [--seed 1] [--threads N]
//!                 [--decks proven|classic|a,b,..]   (default proven, decks.PROVEN_DECKS, since 2026-12-10)
//!                 [--out games.jsonl [--resume]]
//!
//! `--player` is any bot name with its search switch (bot/roster.rs), e.g. "mooo+search:turns=3,samples=8"
//! or plain "mooo" for the baseline.
//!
//! Games come in blocks of four like tools/bot_league.py: one deck pairing per block (every pair of the deck
//! pool and every mirror, in turn), the player in both seats, each seat once going first. Prints one summary
//! line per opponent. `--out` also writes one JSON line per game (opponent, game index, decks, the player's seat and
//! deck, winner), so two runs on the same seed can be compared game by game (tools/value_paired.py). `--resume`
//! keeps the games already in that file and plays only the missing ones (the summary then covers the new ones only).

use std::sync::{Arc, Mutex};
use std::time::Instant;

use lorcana::bot::human::HumanPolicy;
use lorcana::bot::roster;
use lorcana::bot::turnplan::TurnPlanPolicy;
use lorcana::bot::search::{SearchPolicy, SearchStats};
use lorcana::cards::{deck, deck_pool};
use lorcana::policy::Policy;
use lorcana::Game;

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

/// Wraps the searcher so its stats can be read after the game took ownership of the box.
struct Shared(Arc<Mutex<SearchStats>>, SearchPolicy);
impl Policy for Shared {
    fn typed_decisions(&self) -> bool {
        self.1.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.1.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.1.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.1.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[lorcana::Uid]) -> Vec<lorcana::Uid> {
        self.1.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[lorcana::Action]) -> usize {
        let i = self.1.choose_action(g, p, actions);
        *self.0.lock().unwrap() = self.1.stats.clone();
        i
    }
    fn choose(
        &mut self,
        g: &Game,
        p: u8,
        kind: &'static str,
        options: &[lorcana::policy::Choice],
        info: &lorcana::policy::AskInfo,
    ) -> Option<usize> {
        self.1.choose(g, p, kind, options, info)
    }
}

/// The planner alone: its plans count as searched decisions, its changed moves as overruled.
struct SharedPlan(Arc<Mutex<SearchStats>>, TurnPlanPolicy);
impl Policy for SharedPlan {
    fn typed_decisions(&self) -> bool {
        self.1.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.1.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.1.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.1.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[lorcana::Uid]) -> Vec<lorcana::Uid> {
        self.1.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[lorcana::Action]) -> usize {
        let i = self.1.choose_action(g, p, actions);
        let st = &self.1.stats;
        *self.0.lock().unwrap() = SearchStats { decisions: st.decisions, searched: st.plans, changed: st.changed, rollouts: st.nodes, ..Default::default() };
        i
    }
    fn choose(
        &mut self,
        g: &Game,
        p: u8,
        kind: &'static str,
        options: &[lorcana::policy::Choice],
        info: &lorcana::policy::AskInfo,
    ) -> Option<usize> {
        self.1.choose(g, p, kind, options, info)
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let opps: Vec<String> = arg(&args, "--opp").unwrap_or("cody,matt,mooo").split(',').map(String::from).collect();
    let games: u64 = arg(&args, "--games").map_or(72, |x| x.parse().unwrap());
    let seed0: u64 = arg(&args, "--seed").map_or(1, |x| x.parse().unwrap());
    let threads: usize = arg(&args, "--threads")
        .map(|x| x.parse().unwrap())
        .unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()));
    let player = arg(&args, "--player").unwrap_or("mooo+search").to_string();
    let spec = roster::resolve(&player).unwrap_or_else(|e| panic!("{e}"));
    // --decks: "proven" (default since 2026-12-10, decks.PROVEN_DECKS), "classic" (the old 8-deck pool) or a list
    let deck_names: Vec<String> = deck_pool(arg(&args, "--decks").unwrap_or(""));
    let resume = args.iter().any(|a| a == "--resume");
    let mut done: std::collections::HashSet<(String, u64)> = Default::default();
    if let (true, Some(p)) = (resume, arg(&args, "--out")) {
        for l in std::fs::read_to_string(p).unwrap_or_default().lines() {
            if let Ok(v) = serde_json::from_str::<serde_json::Value>(l) {
                done.insert((v["opp"].as_str().unwrap_or("").to_string(), v["game"].as_u64().unwrap_or(u64::MAX)));
            }
        }
    }
    let out: Option<Arc<Mutex<std::fs::File>>> = arg(&args, "--out").map(|p| {
        let f = std::fs::OpenOptions::new().create(true).write(true).append(resume).truncate(!resume).open(p);
        Arc::new(Mutex::new(f.expect("--out")))
    });
    let mut pairs: Vec<(String, String)> = Vec::new();
    for i in 0..deck_names.len() {
        for j in i + 1..deck_names.len() {
            pairs.push((deck_names[i].clone(), deck_names[j].clone()));
        }
    }
    for n in &deck_names {
        pairs.push((n.clone(), n.clone()));
    }
    // (opponent, game index)
    let jobs: Vec<(String, u64)> =
        opps.iter().flat_map(|o| (0..games).map(move |i| (o.clone(), i))).filter(|j| !done.contains(j)).collect();
    let jobs = Arc::new(jobs);
    let next = Arc::new(Mutex::new(0usize));
    // per opponent: wins, losses, draws, searcher decisions, seconds in the searcher, rollouts, overruled
    let results: Arc<Mutex<Vec<(String, [f64; 7])>>> =
        Arc::new(Mutex::new(opps.iter().map(|o| (o.clone(), [0.0; 7])).collect()));
    let t0 = Instant::now();
    let workers: Vec<_> = (0..threads)
        .map(|_| {
            let (jobs, next, results, pairs, spec, out) =
                (jobs.clone(), next.clone(), results.clone(), pairs.clone(), spec.clone(), out.clone());
            std::thread::spawn(move || loop {
                let i = {
                    let mut n = next.lock().unwrap();
                    *n += 1;
                    *n - 1
                };
                let Some((opp, gi)) = jobs.get(i) else { break };
                let (block, k) = (gi / 4, gi % 4);
                let (me_seat, first) = ((k % 2) as u8, (k / 2) as u8);
                let s = seed0 + block;
                let (da, db) = &pairs[block as usize % pairs.len()];
                let stats = Arc::new(Mutex::new(SearchStats::default()));
                let my_seed = s * 13 + 1 + me_seat as u64;
                let me: Box<dyn Policy> = match (&spec.search, &spec.turnplan) {
                    (Some(c), _) => {
                        let bot = roster::make_bot(&spec, my_seed);
                        Box::new(Shared(stats.clone(), SearchPolicy::wrap(bot, c.clone(), my_seed)))
                    }
                    (None, Some(pc)) => {
                        let bot = Box::new(HumanPolicy::new(spec.cfg.clone(), my_seed));
                        Box::new(SharedPlan(stats.clone(), TurnPlanPolicy::wrap(bot, pc.clone(), my_seed)))
                    }
                    (None, None) => roster::build_spec(&spec, my_seed),
                };
                let them = roster::build(opp, s * 13 + 2 - me_seat as u64).unwrap_or_else(|e| panic!("{e}"));
                // seat 0 plays deck a, seat 1 deck b (as bot_league), so the searcher plays each deck of the pair
                let (d0, d1) = (deck(da).expect("deck"), deck(db).expect("deck"));
                let t = Instant::now();
                let mut g = if me_seat == 0 {
                    Game::new([&d0, &d1], [me, them], s, Some(first))
                } else {
                    Game::new([&d0, &d1], [them, me], s, Some(first))
                };
                let w = g.play_game();
                let secs = t.elapsed().as_secs_f64();
                let st = stats.lock().unwrap().clone();
                if std::env::var("LEAGUE_LOG").is_ok() {
                    eprintln!("{opp} #{gi} {da} v {db} seat {me_seat} first {first}: winner {w:?} T{} {secs:.1}s {} searched", g.turn, st.searched);
                }
                if let Some(f) = &out {
                    use std::io::Write;
                    let line = serde_json::json!({"opp": opp, "game": gi, "decks": [da, db], "seat": me_seat,
                        "deck": if me_seat == 0 { da } else { db }, "first": first, "winner": w, "turns": g.turn,
                        "secs": secs});
                    writeln!(f.lock().unwrap(), "{line}").unwrap();
                }
                let mut r = results.lock().unwrap();
                let e = &mut r.iter_mut().find(|x| &x.0 == opp).unwrap().1;
                match w {
                    Some(x) if x == me_seat => e[0] += 1.0,
                    Some(_) => e[1] += 1.0,
                    None => e[2] += 1.0,
                }
                e[3] += (st.searched) as f64;
                e[4] += secs;
                e[5] += st.rollouts as f64;
                e[6] += st.changed as f64;
            })
        })
        .collect();
    for w in workers {
        w.join().unwrap();
    }
    println!(
        "player={player} search={} turnplan={} games/opp={games} seed={seed0} ({:.0}s)",
        spec.search.as_ref().map_or("off".to_string(), |c| serde_json::to_string(c).unwrap()),
        spec.turnplan.as_ref().map_or("off".to_string(), |c| serde_json::to_string(c).unwrap()),
        t0.elapsed().as_secs_f64()
    );
    for (opp, e) in results.lock().unwrap().iter() {
        let n = e[0] + e[1] + e[2];
        let score = (e[0] + 0.5 * e[2]) / n;
        let se = (score * (1.0 - score) / n).sqrt();
        println!(
            "  vs {opp:5}: {:.0}-{:.0}-{:.0}  win {:.1}% +- {:.1}  ({:.2} s/game, {:.0} searched moves/game, {:.0} ms/search, overruled {:.0}%)",
            e[0],
            e[1],
            e[2],
            100.0 * score,
            196.0 * se,
            e[4] / n,
            e[3] / n,
            if e[3] > 0.0 { 1000.0 * e[4] / e[3] } else { 0.0 },
            if e[3] > 0.0 { 100.0 * e[6] / e[3] } else { 0.0 },
        );
    }
    let (seen, changed) = lorcana::bot::deep::counts();
    if seen > 0 {
        println!("  deep principles: changed the bot's top move at {changed} of {seen} decisions ({:.1}%)", 100.0 * changed as f64 / seen as f64);
    }
}
