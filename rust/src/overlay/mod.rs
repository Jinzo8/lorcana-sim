//! The duels.ink overlay's whole /advise answer in Rust (advisor/advise.py advise(), with the Rust search choosing
//! the moves): deck guesses, the move, rest-of-turn plan and scored options, race clock, "what I'm thinking",
//! playbook and matchup tips, and the learned mulligan. rust/src/bin/advise.rs serves it; advisor/advise.py calls
//! that and keeps its own Python code as the fallback when the binary is missing, stale or fails.
//!
//! Overlay only: nothing here changes how the bots play.

pub mod bench;
pub mod line;
pub mod mull;
pub mod text;
pub mod tips;

use std::cell::RefCell;
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::time::{Instant, SystemTime};

use serde_json::{json, Map, Value};

use crate::cards::{db, CardDef};
use crate::game::{Action, Game};
use crate::replay::advisor::build_game;
use crate::replay::py::{as_str, get, list, truthy};
use crate::replay::registry as reg;
use crate::rng::PyRandom;
use crate::state::Uid;

/// advise.REPLAN: ends a plan cut short at a card the game hasn't shown yet
pub const REPLAN: &str = "(then ask again once you see the card: the rest of the turn depends on it)";

/// A position: the game and the player we advise.
pub type Pos<'a> = (&'a Game, u8);

/// Python CARDS.get(cid) (stand-ins included)
/// The overlay's search bot when the request names none (as advisor/advise.py ADVISE_BOT): MOOO + search with the turn
/// planner under it and 100 rollouts a decision (Hayden, 2026-12-11), with SEGHER's set-up lines (bot/lines.rs) as
/// extra candidates (Hayden, 2026-12-11; results/overlay-lines: +4.2 +- 2.5 over 288 paired control-deck games).
pub const DEFAULT_BOT: &str = "mooo+turnplan+search:sims=100,lines=true";

pub fn card_def(cid: &str) -> Option<&'static CardDef> {
    reg::get(&reg::canon(cid))
}

pub fn full_name(cid: &str) -> String {
    card_def(cid).map_or_else(|| cid.to_string(), |d| d.full_name())
}

pub fn type_name(d: &CardDef) -> &'static str {
    d.type_str()
}

/// CPython 3.12+ sum() of floats (Neumaier compensated), so model numbers match Python's to the last bit.
pub fn py_sum(xs: impl Iterator<Item = f64>) -> f64 {
    let (mut f, mut c) = (0.0f64, 0.0f64);
    for x in xs {
        let t = f + x;
        if f.abs() >= x.abs() {
            c += (f - t) + x;
        } else {
            c += (x - t) + f;
        }
        f = t;
    }
    if c != 0.0 && c.is_finite() {
        f += c;
    }
    f
}

/// Python round(x, 1) (correctly rounded, like repr)
pub fn py_round1(x: f64) -> f64 {
    format!("{x:.1}").parse().unwrap_or(x)
}

/// The repo root: `root` from the request, else LORCANA_ROOT, else three folders up from the binary
/// (rust/target/release/advise -> the repo).
fn root(req: &Value) -> PathBuf {
    if let Some(r) = as_str(get(req, "root")) {
        return PathBuf::from(r);
    }
    if let Ok(r) = std::env::var("LORCANA_ROOT") {
        return PathBuf::from(r);
    }
    std::env::current_exe()
        .ok()
        .and_then(|e| e.ancestors().nth(4).map(Path::to_path_buf))
        .unwrap_or_else(|| PathBuf::from("."))
}

thread_local! {
    static FILES: RefCell<HashMap<PathBuf, (Option<SystemTime>, String)>> = RefCell::new(HashMap::new());
    static JSONS: RefCell<HashMap<PathBuf, (Option<SystemTime>, Value)>> = RefCell::new(HashMap::new());
}

/// A text file's contents ("" if missing), re-read when it changes; Windows line ends as Python's text mode reads them.
fn read_text(p: &Path) -> String {
    let mt = std::fs::metadata(p).and_then(|m| m.modified()).ok();
    FILES.with(|f| {
        let mut f = f.borrow_mut();
        if let Some((t, s)) = f.get(p) {
            if *t == mt {
                return s.clone();
            }
        }
        let s = std::fs::read_to_string(p).unwrap_or_default().replace("\r\n", "\n");
        f.insert(p.to_path_buf(), (mt, s.clone()));
        s
    })
}

fn read_json(p: &Path) -> Value {
    let mt = std::fs::metadata(p).and_then(|m| m.modified()).ok();
    JSONS.with(|f| {
        let mut f = f.borrow_mut();
        if let Some((t, v)) = f.get(p) {
            if *t == mt {
                return v.clone();
            }
        }
        let v = std::fs::read_to_string(p).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or(Value::Null);
        f.insert(p.to_path_buf(), (mt, v.clone()));
        v
    })
}

/// A card entry's id: the string itself, or the dict's "id"
fn entry_id(x: &Value) -> Option<String> {
    match x {
        Value::String(s) => Some(s.clone()),
        Value::Object(_) => as_str(get(x, "id")).map(String::from),
        _ => None,
    }
}

/// advise.nearest_deck: the known list sharing the most cards with `ids` (40+), first in DECKS order on ties.
fn nearest_deck(ids: &[Option<String>]) -> Option<String> {
    let mut have: HashMap<&str, i32> = HashMap::new();
    for i in ids.iter().flatten() {
        *have.entry(i.as_str()).or_default() += 1;
    }
    let (mut best, mut best_n) = (None, 0);
    for name in &db().deck_order {
        let mut need: HashMap<&str, i32> = HashMap::new();
        for c in &db().decks[name] {
            *need.entry(c.as_str()).or_default() += 1;
        }
        let n: i32 = need.iter().map(|(c, k)| (*k).min(*have.get(c).unwrap_or(&0))).sum();
        if n > best_n {
            best = Some(name.clone());
            best_n = n;
        }
    }
    if best_n >= 40 {
        best
    } else {
        None
    }
}

/// advise.guess_opp_deck: the first known deck holding every card seen from the opponent (3+ distinct).
fn guess_opp_deck(seen: &[Option<String>]) -> Option<String> {
    let mut distinct: Vec<&Option<String>> = vec![];
    for s in seen {
        if !distinct.contains(&s) {
            distinct.push(s);
        }
    }
    if distinct.len() < 3 {
        return None;
    }
    db().deck_order
        .iter()
        .find(|name| distinct.iter().all(|s| s.as_ref().is_some_and(|s| db().decks[*name].contains(s))))
        .cloned()
}

fn str_of(v: Option<&Value>) -> Option<String> {
    as_str(v).filter(|s| !s.is_empty()).map(String::from)
}

/// The search bot's own mulligan for `hand` (the cards it puts back).
fn roster_mulligan(bot: &str, seed: u64, g: &Game, me: u8, hand: &[Uid]) -> Result<Vec<Uid>, String> {
    // a close variant of a proven list (45+ of its 60 cards) uses that list's learned win model (Hayden 2026-12-11:
    // his Emerald/Steel list, a few cards off emerald-steel-mexico, got the per-card human model instead)
    let mut s = crate::bot::roster::resolve(bot)?;
    s.cfg.mull_near = 45;
    let mut pol = crate::bot::roster::build_spec(&s, seed);
    Ok(pol.mulligan(g, me, hand))
}

/// The mulligan advice from the search bot's own mulligan (`roster_mulligan`).
#[allow(clippy::too_many_arguments)]
fn bot_mulligan(mut out: Map<String, Value>, g: &Game, me: u8, hand: &[Uid], back: &[Uid], refs: &[Option<Value>],
                t0: Instant, model_deck: Option<&str>) -> Value {
    out.insert("mulligan".into(), json!(back.iter().map(|&u| json!({"id": g.c(u).d.id, "name": text::name(g, u),
        "ref": refs.get(u as usize).cloned().flatten()})).collect::<Vec<_>>()));
    let txt = if back.is_empty() {
        "Keep all 7".to_string()
    } else {
        format!("Put back {}: {}", back.len(), back.iter().map(|&u| text::name(g, u)).collect::<Vec<_>>().join(", "))
    };
    out.insert("best".into(), json!({"kind": "mulligan", "text": txt}));
    let cards: Vec<Value> = hand.iter().map(|&u| {
        let d = g.c(u).d;
        json!({"id": d.id, "name": text::name(g, u), "keep": !back.contains(&u), "ref": refs.get(u as usize).cloned().flatten(),
               "delta": null, "reason": format!("{}-cost {}{}", d.cost, type_name(d), if d.inkable { "" } else { ", uninkable" })})
    }).collect();
    out.insert("mulligan_detail".into(), json!({"cards": cards, "going_first": g.first == me, "source": "search bot"}));
    let n = hand.len();
    let first = if g.first == me { "play (no turn-1 draw)" } else { "draw" };
    out.insert("thinking".into(), json!([
        {"topic": "Hand", "text": format!("{}/{n} inkable, {} plays at 2 or less, {} at 5+. On the {first}.",
            hand.iter().filter(|&&u| g.c(u).d.inkable).count(), hand.iter().filter(|&&u| g.c(u).d.cost <= 2).count(),
            hand.iter().filter(|&&u| g.c(u).d.cost >= 5).count())},
        {"topic": "How it decides", "text": match model_deck {
            Some(d) => format!("The bots' learned mulligan for {d} (your list is that list or a close variant): every way \
                to send cards back is scored by its win chance after the redraw, plus how often strong players keep \
                each card."),
            None => "No learned model for a list like this, so it keeps what strong players keep most often with \
                this hand (the hand-aware human model).".to_string(),
        }}]));
    out.insert("matchup_tips".into(), json!([]));
    out.insert("ms".into(), json!(t0.elapsed().as_millis() as u64));
    Value::Object(out)
}

/// The full advice for an advisor state. Errors return Err, so advisor/advise.py answers with its own code instead.
pub fn advise(req: &Value) -> Result<Value, String> {
    let t0 = Instant::now();
    let root = root(req);
    let mut state = req.get("state").ok_or("needs a state")?.clone();
    let bot = as_str(get(req, "bot")).unwrap_or(DEFAULT_BOT).to_string();
    let seed = get(req, "seed").and_then(|v| v.as_u64()).unwrap_or(1);
    let steps = get(req, "plan_steps").and_then(|v| v.as_u64()).unwrap_or(12) as usize;
    let me = get(&state, "me").and_then(|v| v.as_u64()).unwrap_or(0) as u8;
    let players = list(&state, "players").to_vec();
    if players.len() < 2 {
        return Err("needs two players".into());
    }
    let (meps, opp) = (&players[me as usize], &players[1 - me as usize]);
    let mut out = Map::new();

    // which decks: our own from what we can see (duels.ink gives our whole library), theirs by guess
    let mut my_ids: Vec<Option<String>> = list(meps, "hand").iter().map(entry_id).collect();
    my_ids.extend(list(meps, "deck").iter().map(entry_id));
    my_ids.extend(list(meps, "play").iter().map(|c| as_str(get(c, "id")).map(String::from)));
    my_ids.extend(list(meps, "discard").iter().map(entry_id));
    let st = state.as_object_mut().ok_or("state must be an object")?;
    let my_deck: Option<String> = match st.get("my_deck") {
        Some(Value::Array(real)) if !real.is_empty() => {
            let n = real.len();
            let ids: Vec<Option<String>> = real.iter().map(entry_id).collect();
            out.insert("my_deck_list".into(), json!(n));
            let named = st.remove("my_deck_name").and_then(|v| str_of(Some(&v)));
            named.or_else(|| nearest_deck(&ids))
        }
        Some(Value::String(s)) if !s.is_empty() => Some(s.clone()),
        _ => nearest_deck(&my_ids),
    };
    if !truthy(st.get("my_deck")) && my_deck.is_some() && list(meps, "deck").is_empty() {
        st.insert("my_deck".into(), json!(my_deck));
    }
    let mut opp_seen: Vec<Option<String>> = list(opp, "play").iter().map(|c| as_str(get(c, "id")).map(String::from)).collect();
    opp_seen.extend(list(opp, "discard").iter().map(entry_id));
    if !truthy(st.get("opp_deck")) {
        if let Some(g) = guess_opp_deck(&opp_seen) {
            st.insert("opp_deck".into(), json!(g));
            out.insert("opp_deck_guess".into(), json!(g));
        }
    }
    let opp_deck: Option<String> = str_of(st.get("opp_deck"));
    out.insert("my_deck".into(), json!(my_deck));
    out.insert("opp_deck".into(), json!(opp_deck));
    let playbook = read_text(&root.join("docs").join("playbook.md"));
    out.insert("tips".into(), json!(tips::playbook_tips(&playbook, my_deck.as_deref(), 6)));

    let phase = as_str(st.get("phase")).unwrap_or("main").to_string();
    if phase == "finished" {
        out.insert("best".into(), json!({"kind": "done", "text": "Game over"}));
        return Ok(Value::Object(out));
    }
    if phase == "wait" {
        out.insert("best".into(), json!({"kind": "wait", "text": "Waiting for the opponent's mulligan"}));
        return Ok(Value::Object(out));
    }
    if truthy(st.get("prompt")) && phase != "mulligan" {
        let pr = st["prompt"].clone();
        let src = str_of(get(&pr, "source")).map(|s| format!(" ({s})")).unwrap_or_default();
        out.insert("best".into(), json!({"kind": "prompt", "text": format!("Finish the choice on screen{src}")}));
        out.insert("prompt".into(), pr);
        return Ok(Value::Object(out));
    }

    let visible: Vec<String> = players
        .iter()
        .flat_map(|ps| ["hand", "play", "discard"].into_iter().flat_map(move |z| list(ps, z).iter().filter_map(entry_id)))
        .collect();
    let built = build_game(&state, line::policies(&bot, seed, me)?, seed)?;
    let (g, refs) = (&built.game, &built.refs);
    let mut unknown: Vec<String> = built.unknown.iter().filter(|u| visible.contains(u)).cloned().collect();
    unknown.sort();
    unknown.dedup();
    out.insert("unknown_cards".into(), json!(unknown));
    let mut vanilla: Vec<String> = get(&state, "cards").and_then(|c| c.as_object()).map(|o| o.keys().cloned().collect()).unwrap_or_default();
    vanilla.sort();
    out.insert("vanilla_cards".into(), json!(vanilla));

    let models = read_json(&root.join("lorcana").join("mulligan_weights.json"));
    let opp_known = opp_deck.as_deref();
    let my = my_deck.as_deref();
    if phase == "mulligan" {
        let hand: Vec<Uid> = g.pl(me).hand.clone();
        let ids: Vec<&str> = hand.iter().map(|&u| g.c(u).d.id).collect();
        let lib: Vec<&str> = g.pl(me).deck.iter().map(|&u| g.c(u).d.id).collect();
        // LookaheadPolicy(seed).rng, as Python passes it
        let mut rng = PyRandom::new(seed);
        // The old Python per-deck model (lorcana/mulligan_weights.json, 5 decks) only with "old_mull": true in the
        // request (advise.py sends it when LORCANA_OLD_MULL=1): it
        // is a linear fit whose keeps all score within a point of each other, and it sent back Angel - Siren Singer
        // (a turn-1 play on the draw) to keep Don Karnage and Circle of Life (Hayden 2026-12-11). The bots' learned
        // win model keeps Angel there.
        let old = truthy(req.get("old_mull")) || std::env::var("LORCANA_OLD_MULL").is_ok_and(|v| v == "1");
        let info = my
            .filter(|_| old)
            .and_then(|d| mull::explain_bottom(&models, &ids, &lib, g.first == me, d, opp_known, &mut rng));
        let Some(info) = info else {
            // the search bot's own mulligan: the learned win model for a proven list or a close variant
            // (bot/mullmodel.rs), else the hand-aware human model (bot/handink.rs), never the Python AI's "send back
            // expensive and uninkable cards" rule
            let back = roster_mulligan(&bot, seed, g, me, &hand)?;
            let used = crate::bot::mullmodel::model_deck(g, me, &hand, 45);
            return Ok(bot_mulligan(out, g, me, &hand, &back, refs, t0, used));
        };
        let back: Vec<Uid> = info.back.iter().map(|&i| hand[i]).collect();
        out.insert("mulligan".into(), json!(back.iter().map(|&u| json!({"id": g.c(u).d.id, "name": text::name(g, u),
            "ref": refs.get(u as usize).cloned().flatten()})).collect::<Vec<_>>()));
        let txt = if back.is_empty() {
            "Keep all 7".to_string()
        } else {
            format!("Put back {}: {}", back.len(), back.iter().map(|&u| text::name(g, u)).collect::<Vec<_>>().join(", "))
        };
        out.insert("best".into(), json!({"kind": "mulligan", "text": txt}));
        out.insert("mulligan_detail".into(), text::mulligan_detail(g, me, &hand, &info, refs));
        out.insert("thinking".into(), json!(text::mulligan_thinking((g, me), &ids, my, opp_known, Some(&info))));
        let mut weights: Vec<(String, f64)> = vec![];
        for c in ids.iter().chain(&lib) {
            if let Some(w) = info.model.weight(c) {
                if !weights.iter().any(|(k, _)| k == c) {
                    weights.push((c.to_string(), w));
                }
            }
        }
        out.insert("matchup_tips".into(), json!(tips::matchup_tips(&playbook, my, opp_known, true, &weights, (g, me))));
        out.insert("ms".into(), json!(t0.elapsed().as_millis() as u64));
        return Ok(Value::Object(out));
    }

    // advise._deck_weights: the learned opening-hand model's per-card weights, or none
    let weights: Vec<(String, f64)> = my
        .and_then(|d| mull::HandModel::new(&models, d, opp_known))
        .map(|m| m.names.iter().zip(&m.w).filter_map(|(n, w)| n.strip_prefix("has:").map(|c| (c.to_string(), *w))).collect())
        .unwrap_or_default();
    out.insert("matchup_tips".into(), json!(tips::matchup_tips(&playbook, my, opp_known, false, &weights, (g, me))));
    let race_future = read_json(&root.join("lorcana").join("eval_weights.json"))
        .get("race_future")
        .and_then(|v| v.as_f64())
        .unwrap_or(0.6);
    if g.active != me {
        out.insert("best".into(), json!({"kind": "wait", "text": "Opponent's turn"}));
        out.insert("race".into(), text::race(g, me, race_future));
        out.insert("thinking".into(), json!(text::thinking(g, me, opp_known, false, None, &[])));
        return Ok(Value::Object(out));
    }

    out.insert("race".into(), text::race(g, me, race_future));
    let ln = line::search_line(g, &bot, seed, me, steps)?;
    let mut plan: Vec<String> = vec![];
    let mut plan_acts: Vec<Value> = vec![];
    let mut plan_cards: Vec<(String, String)> = vec![];
    for (k, a) in ln.plan.iter().enumerate() {
        let h = &ln.games[k];
        let mut t = text::describe(h, a);
        if !ln.notes[k].is_empty() {
            t += &format!("  [{}]", ln.notes[k].join("; "));
        }
        plan.push(t);
        let j = text::act_json(h, a, refs);
        for c in j["cards"].as_array().unwrap() {
            plan_cards.push((c["id"].as_str().unwrap().to_string(), c["name"].as_str().unwrap().to_string()));
        }
        plan_acts.push(j);
    }
    if ln.end == "won" {
        plan.push("(wins the game)".into());
    } else if ln.end == "replan" {
        plan.push(REPLAN.into());
    }
    out.insert("plan".into(), json!(plan));
    out.insert("plan_actions".into(), json!(plan_acts));
    out.insert("lore_after_plan".into(), json!([ln.after.pl(me).lore, ln.after.pl(Game::opp(me)).lore]));
    let best = &ln.plan[0];
    let best_j = text::act_json(g, best, refs);
    let mut best_v = best_j.clone();
    best_v["score"] = Value::Null;
    out.insert("best".into(), best_v.clone());
    // other options: the search's mean rollout win chance for each candidate it played out
    let mut ranking: Vec<Value> = vec![];
    if let Some(rg) = ln.games.get(ln.scored_step) {
        let mut sc = ln.scores.clone();
        sc.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap());
        let legal = rg.legal_actions();
        for (a, mean, n) in sc {
            if legal.contains(&a) {
                let mut r = json!({"score": py_round1(mean * 100.0), "rollouts": n});
                for (k, v) in text::act_json(rg, &a, refs).as_object().unwrap() {
                    r[k] = v.clone();
                }
                ranking.push(r);
            }
        }
    }
    let mut all = vec![best_v];
    all.extend(ranking.iter().filter(|r| r["text"] != best_j["text"]).cloned());
    out.insert("ranking".into(), json!(all));
    out.insert("score_kind".into(), json!("win chance %"));
    out.insert("rust_ms".into(), json!(ln.ms));
    out.insert("engine".into(), json!("rust"));
    let mut why: Vec<text::Why> = vec![];
    if matches!(best, Action::Ink(_)) {
        why.push(text::Why::Ink(text::describe(g, best)));
    }
    // the move shown first, then the best-scored other one: the pick need not be the top score (the AI's own move
    // stands unless another beats it by the search's margin), and the text must not read as if the top were played
    let mut shown: Vec<&Value> = ranking.iter().filter(|r| r["text"] == best_j["text"]).take(1).collect();
    shown.extend(ranking.iter().filter(|r| r["text"] != best_j["text"]).take(2 - shown.len()));
    for r in shown {
        why.push(text::Why::Score(r["score"].as_f64().unwrap(), r["text"].as_str().unwrap().to_string()));
    }
    if why.is_empty() && crate::bot::sanity::info_move(g, best) {
        // information first, and the plan stops at what it finds: the search's scores are for a later step
        why.push(text::Why::Info(text::describe(g, best)));
    }
    let mut thinking = text::thinking(g, me, opp_known, true, Some(&ln.after), &why);
    if let Some(card) = &ln.refit {
        let at = thinking.iter().position(|t| t["topic"] == "Why this move").map_or(0, |i| i + 1);
        thinking.insert(at, json!({"topic": "Why this order", "text": format!(
            "{card} is moved earlier: in the search's own order the turn left ink unused; this order fits more of \
             your hand into this turn's ink (cost reductions apply to the next card).")}));
    }
    out.insert("thinking".into(), json!(thinking));
    let mut held: Vec<String> = g.legal_actions().iter().filter(|a| line::blind(g, a)).map(|a| text::name(g, line::main_card(a).unwrap())).collect();
    held.sort();
    held.dedup();
    let warn = text::standin_warnings(g, me, &plan_cards, &held);
    out.insert("confidence".into(), json!(if warn.is_empty() { "normal" } else { "low" }));
    out.insert("warnings".into(), json!(warn));
    out.insert("ms".into(), json!(t0.elapsed().as_millis() as u64));
    Ok(Value::Object(out))
}
