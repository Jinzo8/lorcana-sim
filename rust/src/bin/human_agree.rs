//! How often does a bot pick the move a real player made? Scores any roster bots, decision by decision, against the
//! moves in tools/human_games.py's output (decisions.jsonl + games.jsonl), e.g. the spectated duels.ink games of
//! results/spectate-* (which the v5 human move model never trained on: it learned from the replays only).
//!
//!     human_agree --decisions DIR/decisions.jsonl --games DIR/games.jsonl --bots human,mooo,mooo+search
//!                 [--limit N] [--every K] [--threads 4] [--out rows.jsonl]
//!
//! Positions: every main-phase decision of the player whose turn it is, except inking (scored apart by the ink
//! models), with 2+ different non-ink moves in the sim and the player's move among them. A spectated player's hand
//! is hidden, so it is rebuilt as the cards they played, shifted, sang or inked later in the same turn (as
//! tools/spectate_vs_bot.py and the v4 model's `--partial-hands`); in their own games the logged hand is kept.
//! Moves count as the same when they do the same thing by card id (either copy of a card, play/shift/sing = play).
//! Each bot is built fresh for every position (the v5 model's turn context then starts empty, for every bot alike).
//! `--every K` keeps every K-th position (searched bots cost ~0.3 s a position). Prints one line per bot: top-1
//! agreement overall and by the player's move kind.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::io::{BufRead, Write};
use std::sync::{Arc, Mutex};

use lorcana::bot::roster;
use lorcana::policy::Policy;
use lorcana::replay::advisor::build_game;
use lorcana::replay::registry::canon;
use lorcana::state::Uid;
use lorcana::{Action, Game};
use serde_json::{json, Value};

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

fn group(kind: &str) -> &str {
    match kind {
        "play" | "shift" | "sing" => "play",
        "ability" | "gen_ability" => "ability",
        k => k,
    }
}

/// (kind group, card ids) of a sim move
fn sim_key(g: &Game, a: &Action) -> String {
    let id = |u: &Uid| canon(g.c(*u).d.id);
    let cards: Vec<String> = match a {
        Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) | Action::Quest(u) | Action::Ability(u, ..) | Action::GenAbility(u, _) => {
            vec![id(u)]
        }
        Action::Challenge(x, y) | Action::Move(x, y) => vec![id(x), id(y)],
        _ => vec![],
    };
    format!("{} {}", group(a.kind()), cards.join(" "))
}

/// the same key for a logged move
fn human_key(a: &Value) -> String {
    let kind = a["kind"].as_str().unwrap_or("");
    let cards: Vec<String> = a["cards"].as_array().map(|v| v.iter().filter_map(|c| c.as_str()).map(canon).collect()).unwrap_or_default();
    let n = match group(kind) {
        "challenge" | "move" => 2,
        "end" => 0,
        _ => 1,
    };
    format!("{} {}", group(kind), cards.into_iter().take(n).collect::<Vec<_>>().join(" "))
}

struct Pos {
    game: String,
    state: Value,
    seat: u8,
    key: String,
    kind: String,
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let dec_path = arg(&args, "--decisions").expect("--decisions");
    let games_path = arg(&args, "--games").expect("--games");
    let bots: Vec<String> = arg(&args, "--bots").unwrap_or("human,mooo").split(',').map(String::from).collect();
    let limit: usize = arg(&args, "--limit").map_or(usize::MAX, |x| x.parse().unwrap());
    let every: usize = arg(&args, "--every").map_or(1, |x| x.parse().unwrap());
    let threads: usize = arg(&args, "--threads").map_or(4, |x| x.parse().unwrap());

    let mut spectated: HashSet<String> = HashSet::new();
    for l in std::fs::read_to_string(games_path).expect("--games").lines() {
        let v: Value = serde_json::from_str(l).unwrap();
        if v["pov"].as_str() == Some("spectate") {
            spectated.insert(v["game_id"].as_str().unwrap_or("").to_string());
        }
    }
    // group the decisions by (game, turn, seat)
    let f = std::fs::File::open(dec_path).expect("--decisions");
    let mut turns: Vec<((String, i64, i64), Vec<Value>)> = vec![];
    for l in std::io::BufReader::new(f).lines() {
        let d: Value = serde_json::from_str(&l.unwrap()).unwrap();
        let k = (d["game_id"].as_str().unwrap_or("").to_string(), d["turn"].as_i64().unwrap_or(0), d["seat"].as_i64().unwrap_or(0));
        match turns.last_mut() {
            Some((k0, v)) if *k0 == k => v.push(d),
            _ => turns.push((k, vec![d])),
        }
    }
    let mut pos: Vec<Pos> = vec![];
    for ((gid, _, seat), ds) in &turns {
        let spect = spectated.contains(gid);
        for (i, d) in ds.iter().enumerate() {
            let a = &d["action"];
            let kind = a["kind"].as_str().unwrap_or("");
            if matches!(kind, "ink" | "mulligan" | "boost" | "choose_starting_player") {
                continue;
            }
            let mut st = d["state"].clone();
            if st["active"].as_i64() != Some(*seat) || st["phase"].as_str().map_or(false, |p| p != "main") {
                continue;
            }
            if spect {
                let hand: Vec<Value> = ds[i..]
                    .iter()
                    .filter(|e| matches!(e["action"]["kind"].as_str(), Some("play" | "shift" | "ink" | "sing")))
                    .filter_map(|e| e["action"]["cards"].get(0).cloned())
                    .map(|c| json!({"id": c}))
                    .collect();
                st["players"][*seat as usize]["hand"] = Value::Array(hand);
                if let Some(o) = st["players"][*seat as usize].as_object_mut() {
                    o.remove("hand_count");
                }
            }
            st["me"] = json!(seat);
            pos.push(Pos { game: gid.clone(), state: st, seat: *seat as u8, key: human_key(a), kind: group(kind).to_string() });
        }
    }
    let pos: Vec<Pos> = pos.into_iter().step_by(every.max(1)).take(limit).collect();
    eprintln!("{} candidate positions", pos.len());

    // per bot: kind -> [agree, n]
    let results: Arc<Mutex<HashMap<String, BTreeMap<String, [u64; 2]>>>> = Default::default();
    let skipped = Arc::new(Mutex::new([0u64; 3]));
    let out = arg(&args, "--out").map(|p| Arc::new(Mutex::new(std::fs::File::create(p).expect("--out"))));
    let pos = Arc::new(pos);
    let next = Arc::new(Mutex::new(0usize));
    let workers: Vec<_> = (0..threads)
        .map(|_| {
            let (pos, next, results, skipped, bots, out) = (pos.clone(), next.clone(), results.clone(), skipped.clone(), bots.clone(), out.clone());
            std::thread::spawn(move || loop {
                let i = {
                    let mut n = next.lock().unwrap();
                    *n += 1;
                    *n - 1
                };
                let Some(p) = pos.get(i) else { break };
                let seed = 1000 + i as u64;
                let mk = || -> [Box<dyn Policy>; 2] { [roster::build("mooo", seed).unwrap(), roster::build("mooo", seed + 1).unwrap()] };
                let Ok(built) = build_game(&p.state, mk(), seed) else {
                    skipped.lock().unwrap()[0] += 1;
                    continue;
                };
                let g: Game = built.game;
                if g.active != p.seat || g.ended {
                    skipped.lock().unwrap()[0] += 1;
                    continue;
                }
                let acts: Vec<Action> = g.legal_actions().into_iter().filter(|a| !matches!(a, Action::Ink(_))).collect();
                let keys: Vec<String> = acts.iter().map(|a| sim_key(&g, a)).collect();
                if !keys.contains(&p.key) {
                    skipped.lock().unwrap()[1] += 1;
                    continue;
                }
                if keys.iter().collect::<HashSet<_>>().len() < 2 {
                    skipped.lock().unwrap()[2] += 1;
                    continue;
                }
                let mut picks = serde_json::Map::new();
                for b in &bots {
                    let mut pol = roster::build(b, seed).unwrap_or_else(|e| panic!("{e}"));
                    let h = g.clone_with(mk());
                    let j = pol.choose_action(&h, p.seat, &acts);
                    let ok = keys[j] == p.key;
                    picks.insert(b.clone(), json!(keys[j]));
                    let mut r = results.lock().unwrap();
                    let m = r.entry(b.clone()).or_default();
                    for k in ["all", p.kind.as_str()] {
                        let e = m.entry(k.to_string()).or_insert([0, 0]);
                        e[0] += ok as u64;
                        e[1] += 1;
                    }
                }
                if let Some(o) = &out {
                    let line = json!({"game": p.game, "seat": p.seat, "human": p.key, "n_moves": acts.len(), "bots": picks});
                    writeln!(o.lock().unwrap(), "{line}").unwrap();
                }
            })
        })
        .collect();
    for w in workers {
        w.join().unwrap();
    }
    let s = skipped.lock().unwrap();
    eprintln!("skipped: {} not rebuilt, {} human move not legal in the sim, {} only one move", s[0], s[1], s[2]);
    let r = results.lock().unwrap();
    for b in &bots {
        let Some(m) = r.get(b) else { continue };
        let pct = |k: &str| m.get(k).map_or("-".to_string(), |e| format!("{:.1}% ({})", 100.0 * e[0] as f64 / e[1].max(1) as f64, e[1]));
        println!(
            "{b:<28} all {}  play {}  quest {}  challenge {}  end {}  ability {}  move {}",
            pct("all"),
            pct("play"),
            pct("quest"),
            pct("challenge"),
            pct("end"),
            pct("ability"),
            pct("move")
        );
    }
}
