//! The overlay's words: advisor/advise.py describe/_act_json/_race/_standin_warnings/_mulligan_detail and
//! advisor/thinking.py, on the Rust game.

use serde_json::{json, Value};

use super::mull::Explained;
use super::{card_def, py_round1, type_name, Pos};
use crate::abilities as ab;
use crate::game::{Action, Game};
use crate::replay::registry::{self as reg, Standin};
use crate::state::Uid;

const WIN: i32 = 20;

pub fn name(g: &Game, u: Uid) -> String {
    g.c(u).d.full_name()
}

/// advise._which: the card's name, as "the other <name>" when another copy of it in play is already exerted (two
/// Day Camp Judys: one quested, the other challenges)
fn which(g: &Game, u: Uid) -> String {
    let c = g.c(u);
    let nm = name(g, u);
    let other = !c.exerted && g.pl(c.owner).play.iter().any(|&v| v != u && name(g, v) == nm && g.c(v).exerted);
    if other {
        format!("the other {nm}")
    } else {
        nm
    }
}

/// advise._paid: what playing card u costs now ("N ink", or "free" when a discount covers it all)
fn paid(g: &Game, u: Uid) -> String {
    let p = g.c(u).owner;
    let d = g.c(u).d;
    let n = if d.is_char() { g.char_cost(p, u, d.cost) } else { g.other_cost(p, u) };
    if n == 0 && d.cost > 0 {
        "free".into()
    } else {
        format!("{n} ink")
    }
}

/// advise.describe(g, a)
pub fn describe(g: &Game, a: &Action) -> String {
    let n = |u: &Uid| name(g, *u);
    match a {
        Action::Ink(u) => format!("Ink {}", n(u)),
        Action::Play(u) => format!("Play {} ({})", n(u), paid(g, *u)),
        Action::Shift(u, t, _) => format!("Shift {} onto {}", n(u), n(t)),
        Action::Sing(u, s) => format!("Sing {} with {}", n(u), s.iter().map(n).collect::<Vec<_>>().join(", ")),
        Action::Quest(u) => format!("Quest with {} (+{} lore)", which(g, *u), ab::lore_value(g, *u)),
        Action::Challenge(a, t) => format!("Challenge {} with {}", n(t), which(g, *a)),
        Action::Boost(u) => format!("Boost {}", n(u)),
        Action::Ability(u, k, t) => {
            let on = t.map(|t| format!(" on {}", n(&t))).unwrap_or_default();
            format!("Use {}: {}{on}", n(u), k.replace('_', " ").to_uppercase())
        }
        Action::GenAbility(u, _) => format!("Use {}'s ability", n(u)),
        Action::Move(u, l) => format!("Move {} to {}", n(u), n(l)),
        Action::End => "End turn".into(),
    }
}

/// The cards a move names, in Python's order (the ints of the action tuple; a song first, then its singers).
fn action_cards(a: &Action) -> Vec<Uid> {
    match a {
        Action::Ink(u) | Action::Play(u) | Action::Quest(u) | Action::Boost(u) | Action::GenAbility(u, _) => vec![*u],
        Action::Shift(u, t, t2) => [Some(*u), Some(*t), *t2].into_iter().flatten().collect(),
        Action::Sing(u, s) => std::iter::once(*u).chain(s.iter().copied()).collect(),
        Action::Challenge(a, t) | Action::Move(a, t) => vec![*a, *t],
        Action::Ability(u, _, t) => std::iter::once(*u).chain(*t).collect(),
        Action::End => vec![],
    }
}

/// advise._act_json(g, a, refs)
pub fn act_json(g: &Game, a: &Action, refs: &[Option<Value>]) -> Value {
    let cards: Vec<Value> = action_cards(a)
        .into_iter()
        .map(|u| json!({"id": g.c(u).d.id, "name": name(g, u), "ref": refs.get(u as usize).cloned().flatten()}))
        .collect();
    json!({"kind": a.kind(), "text": describe(g, a), "cards": cards})
}

fn board_lore(g: &Game, p: u8) -> i32 {
    crate::bot::eval::board_lore(g, p)
}

/// ai.turns_to_win as a JSON number (int 0 when already there, like Python) and as f64
fn turns_to_win(g: &Game, p: u8, race_future: f64) -> f64 {
    let need = (WIN - g.pl(p).lore).max(0);
    if need == 0 {
        return 0.0;
    }
    need as f64 / (board_lore(g, p) as f64 + race_future)
}

/// advise._race
pub fn race(g: &Game, me: u8, race_future: f64) -> Value {
    let o = Game::opp(me);
    let (t_me, t_op) = (turns_to_win(g, me, race_future), turns_to_win(g, o, race_future));
    let fmt = |t: f64| if t == 0.0 { "now".to_string() } else { format!("~{t:.1} turns") };
    let lead = if t_me < t_op - 0.5 {
        "you're ahead in the race"
    } else if t_op < t_me - 0.5 {
        "they're ahead in the race"
    } else {
        "the race is close"
    };
    let num = |t: f64| if t == 0.0 { json!(0) } else { json!(py_round1(t)) };
    json!({"me": num(t_me), "opp": num(t_op),
           "text": format!("Lore {}-{}. At this pace you reach 20 in {}, they do in {}: {lead}.",
                           g.pl(me).lore, g.pl(o).lore, fmt(t_me), fmt(t_op))})
}

/// thinking._names: distinct names, "a, b and c", at most `limit` then "+N more"
fn names(xs: &[String], limit: usize) -> String {
    let mut v: Vec<&String> = Vec::new();
    for x in xs {
        if !v.contains(&x) {
            v.push(x);
        }
    }
    match v.len() {
        0 => String::new(),
        n if n > limit => {
            format!("{} +{} more", v[..limit].iter().map(|s| s.as_str()).collect::<Vec<_>>().join(", "), n - limit)
        }
        1 => v[0].clone(),
        n => format!("{} and {}", v[..n - 1].iter().map(|s| s.as_str()).collect::<Vec<_>>().join(", "), v[n - 1]),
    }
}

fn can_banish(g: &Game, att: Uid, dfn: Uid) -> bool {
    if !ab::can_challenge(g, att) || !ab::can_be_challenged(g, dfn, Some(att)) {
        return false;
    }
    if ab::has_evasive(g, dfn) && !(ab::has_evasive(g, att) || ab::has_alert(g, att)) {
        return false;
    }
    let dmg = (ab::strength(g, att, true) - ab::resist(g, dfn)).max(0);
    dmg >= ab::willpower(g, dfn) - g.c(dfn).damage
}

fn tip(topic: &str, text: String) -> Value {
    json!({"topic": topic, "text": text})
}

fn lethal_checks(g: &Game, me: u8) -> Vec<Value> {
    let o = Game::opp(me);
    let (my, op) = (g.pl(me).lore, g.pl(o).lore);
    let (my_rate, op_rate) = (board_lore(g, me), board_lore(g, o));
    let mut tips = vec![];
    if op_rate > 0 && WIN - op <= op_rate {
        tips.push(tip("Lethal check", format!("They have lethal on board ({op} + {op_rate}). The line must remove questers or win first.")));
    }
    if my_rate > 0 && WIN - my <= my_rate {
        tips.push(tip("Lethal check", format!("You have lethal on board ({my} + {my_rate}).")));
    }
    tips
}

/// A score in "why this move": a number, or "ink" for an ink drop (which rollouts don't score)
pub enum Why {
    Ink(String),
    /// an information move put first, whose scores belong to a later step
    Info(String),
    Score(f64, String),
}

/// thinking.move_choice(ranking, win=True): the Rust search's win chances
fn move_choice(ranking: &[Why]) -> Option<Value> {
    let mut r = ranking;
    if r.is_empty() {
        return None;
    }
    let mut pre = String::new();
    if let Why::Info(t) = &r[0] {
        return Some(tip("Why this move", format!("{t}: it draws or looks at cards, so it goes first (information first); \
                                                  the rest of the turn is planned once you see what it finds.")));
    }
    if let Why::Ink(t) = &r[0] {
        pre = format!("{t}: the AI inks first, choosing the card by its ink rule (not rollouts). Next decision: ");
        r = &r[1..];
        if r.is_empty() {
            return Some(tip("Why this move", pre.trim().to_string()));
        }
    }
    let sc = |w: &Why| match w {
        Why::Score(s, t) => (*s, t.clone()),
        Why::Ink(t) | Why::Info(t) => (0.0, t.clone()),
    };
    if r.len() == 1 {
        return Some(tip("Why this move", format!("{pre}Only scored option: {}.", sc(&r[0]).1)));
    }
    let ((s1, a1), (s2, a2)) = (sc(&r[0]), sc(&r[1]));
    let gap = s1 - s2;
    let close = if gap < 0.0 {
        " The AI's own pick stands unless another move beats it by 3 points in the rollouts."
    } else if gap.abs() < 2.0 {
        " Close call: the rollouts can't really separate these."
    } else {
        ""
    };
    Some(tip("Why this move", format!("{pre}Win chance in the search's rollouts: {a1} {s1:.0}% vs {a2} {s2:.0}% ({gap:+.1} points).{close}")))
}

fn exposure(g: &Game, me: u8, after: Option<&Game>) -> Option<Value> {
    let h = after.unwrap_or(g);
    let o = Game::opp(me);
    let theirs: Vec<Uid> = h.chars(o).into_iter().filter(|&a| ab::can_challenge(h, a)).collect();
    let mut hit: Vec<(String, Vec<String>)> = vec![];
    for u in h.chars(me) {
        if !h.c(u).exerted {
            continue;
        }
        let by: Vec<String> = theirs.iter().filter(|&&a| can_banish(h, a, u)).map(|&a| name(h, a)).collect();
        if !by.is_empty() {
            let n = name(h, u);
            match hit.iter_mut().find(|(k, _)| *k == n) {
                Some(e) => e.1 = by,
                None => hit.push((n, by)),
            }
        }
    }
    if hit.is_empty() {
        if after.is_some() && !h.chars(me).is_empty() {
            return Some(tip("Exposure", "After this line nothing of yours that ends exerted can be banished by a challenge from their current board.".into()));
        }
        return None;
    }
    let parts: Vec<String> = hit.iter().map(|(n, b)| format!("{n} (by {})", names(b, 2))).collect();
    let when = if after.is_some() { "After this line, exerted and banishable next turn" } else { "Exerted and banishable now" };
    Some(tip("Exposure", format!("{when}: {}. Doesn't count tricks in their hand.", parts.join("; "))))
}

fn threats(g: &Game, me: u8) -> Option<Value> {
    let o = Game::opp(me);
    let mut theirs: Vec<Uid> = g.chars(o).into_iter().collect();
    if theirs.is_empty() {
        return None;
    }
    theirs.sort_by_key(|&u| (-ab::lore_value(g, u), -ab::strength(g, u, false)));
    let mut parts = vec![];
    for &u in theirs.iter().take(2) {
        let c = g.c(u);
        let st = if c.exerted { "exerted" } else { "ready" };
        let killers: Vec<String> = g
            .chars(me)
            .into_iter()
            .filter(|&a| !g.c(a).exerted && g.is_dry(a) && c.exerted && can_banish(g, a, u))
            .map(|a| name(g, a))
            .collect();
        let k = if killers.is_empty() { String::new() } else { format!(", you can banish it with {}", names(&killers, 2)) };
        parts.push(format!("{} ({} lore, {}/{}, {st}{k})", name(g, u), ab::lore_value(g, u), ab::strength(g, u, false),
                           ab::willpower(g, u) - c.damage));
    }
    Some(tip("Their questers", parts.join("; ") + "."))
}

fn opp_next(g: &Game, me: u8, opp_deck: Option<&str>) -> Value {
    let o = Game::opp(me);
    let op = g.pl(o);
    let ink_next = op.inkwell.len() as i32 + 1;
    let base = format!("{} cards in hand, up to {ink_next} ink", op.hand.len());
    let list = opp_deck.and_then(|d| crate::cards::db().decks.get(d).filter(|_| crate::cards::db().deck_order.iter().any(|x| x == d)));
    let Some(list) = list else {
        return tip("Their next turn", base + ". Deck not identified yet, so it's modelled loosely.");
    };
    let d = opp_deck.unwrap();
    let mut left: Vec<(String, i32)> = vec![];
    for c in list {
        match left.iter_mut().find(|(k, _)| k == c) {
            Some(e) => e.1 += 1,
            None => left.push((c.clone(), 1)),
        }
    }
    for &u in op.play.iter().chain(&op.discard).chain(&op.inkwell) {
        if let Some(e) = left.iter_mut().find(|(k, _)| k == g.c(u).d.id) {
            e.1 -= 1;
        }
    }
    let mut cands: Vec<(i32, String)> = left
        .iter()
        .filter(|(_, n)| *n > 0)
        .filter_map(|(c, _)| card_def(c))
        .filter(|d| ink_next - 1 <= d.cost && d.cost <= ink_next)
        .map(|d| (d.cost, d.full_name()))
        .collect();
    cands.sort();
    cands.reverse();
    if cands.is_empty() {
        return tip("Their next turn", format!("{base} (assuming {d})."));
    }
    let ns: Vec<String> = cands.into_iter().map(|(_, n)| n).collect();
    tip("Their next turn", format!("{base}. Assuming {d}, likely plays at that cost: {}.", names(&ns, 4)))
}

/// thinking.thinking(g, me, ..., my_turn, after, ranking, win=True)
pub fn thinking(g: &Game, me: u8, opp_deck: Option<&str>, my_turn: bool, after: Option<&Game>, ranking: &[Why]) -> Vec<Value> {
    let mut tips = lethal_checks(g, me);
    if my_turn {
        tips.extend(move_choice(ranking));
    }
    tips.extend(exposure(g, me, if my_turn { after } else { None }));
    tips.extend(threats(g, me));
    tips.push(opp_next(g, me, opp_deck));
    tips
}

/// thinking.mulligan_thinking
pub fn mulligan_thinking(pos: Pos, hand_ids: &[&str], my_deck: Option<&str>, opp_deck: Option<&str>, info: Option<&Explained>) -> Vec<Value> {
    let (g, me) = pos;
    let d: Vec<_> = hand_ids.iter().filter_map(|c| card_def(c)).collect();
    let first = g.first == me;
    let n = d.len();
    let mut tips = vec![tip("Hand", format!(
        "{}/{n} inkable, {} plays at 2 or less, {} at 5+. On the {}.",
        d.iter().filter(|d| d.inkable).count(), d.iter().filter(|d| d.cost <= 2).count(),
        d.iter().filter(|d| d.cost >= 5).count(), if first { "play (no turn-1 draw)" } else { "draw" }))];
    match info {
        Some(info) => {
            let vs = match opp_deck {
                Some(o) => format!(" vs {o}"),
                None => " (opponent unknown: averaged over matchups)".into(),
            };
            tips.push(tip("How it decides", format!(
                "Scores all {} ways to send cards back: each kept set is refilled from 48 sampled draws and rated by a \
                 win-probability model fit on {} sim games{vs}. Keep 7 rates {:.1}%, the pick {:.1}%.",
                (1u64 << n) - 1, my_deck.unwrap_or("None"), info.keep_prob * 100.0, info.best_prob * 100.0)));
        }
        None => tips.push(tip("How it decides", "No learned model for this deck, so it uses the AI's simple rule (send back expensive and uninkable cards).".into())),
    }
    tips
}

/// advise._mulligan_detail
pub fn mulligan_detail(g: &Game, me: u8, hand: &[Uid], info: &Explained, refs: &[Option<Value>]) -> Value {
    let first = g.first == me;
    let cards: Vec<Value> = hand
        .iter()
        .enumerate()
        .map(|(i, &u)| {
            let d = g.c(u).d;
            let keep = !info.back.contains(&i);
            let delta = info.solo[i];
            let mut bits = vec![format!("{}-cost {}{}", d.cost, type_name(d), if d.inkable { "" } else { ", uninkable" })];
            if let Some(w) = info.model.weight(d.id) {
                bits.push(format!("opening-hand weight {w:+.2}"));
            }
            bits.push(format!("bottom only this: {:+.1}%", delta * 100.0));
            json!({"id": d.id, "name": name(g, u), "keep": keep, "ref": refs.get(u as usize).cloned().flatten(),
                   "delta": py_round1(delta * 100.0), "reason": bits.join("; ")})
        })
        .collect();
    let opts: Vec<Value> = info
        .options
        .iter()
        .map(|(back, p)| {
            let ns: Vec<String> = back.iter().map(|&i| name(g, hand[i])).collect();
            let text = if ns.is_empty() { "Keep all 7".to_string() } else { format!("Put back {}: {}", ns.len(), ns.join(", ")) };
            json!({"text": text, "pct": py_round1(p * 100.0)})
        })
        .collect();
    json!({"cards": cards, "going_first": first, "source": "learned model",
           "keep_all_pct": py_round1(info.keep_prob * 100.0), "options": opts})
}

/// advise._standin_warnings
pub fn standin_warnings(g: &Game, me: u8, plan_cards: &[(String, String)], held: &[String]) -> Vec<String> {
    let mut warn = vec![];
    if !held.is_empty() {
        warn.push(format!("You hold {}, which the sim doesn't know at all. The suggestion doesn't play or ink it, so check whether using it is better.", held.join(", ")));
    }
    let mut used: Vec<String> = plan_cards
        .iter()
        .filter(|(id, _)| reg::standin(id) == Some(Standin::Vanilla))
        .map(|(_, n)| n.clone())
        .collect();
    used.sort();
    used.dedup();
    if !used.is_empty() {
        warn.push(format!("This line uses {}: the sim knows its stats but not its abilities, so double-check it.", used.join(", ")));
    }
    let mut theirs: Vec<String> = g
        .pl(Game::opp(me))
        .play
        .iter()
        .filter(|&&u| reg::standin(g.c(u).d.id).is_some())
        .map(|&u| name(g, u))
        .collect();
    theirs.sort();
    theirs.dedup();
    if !theirs.is_empty() {
        warn.push(format!("Opponent's {} is played as a plain stand-in, so their threats may be misjudged.", theirs.join(", ")));
    }
    warn
}
