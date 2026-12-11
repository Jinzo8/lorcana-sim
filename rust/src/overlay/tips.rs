//! docs/playbook.md tips: advisor/advise.py playbook_tips and advisor/matchup.py matchup_tips.

use serde_json::{json, Value};

use super::{card_def, full_name, Pos};
use crate::game::Game;

fn heading(deck: &str) -> Option<&'static str> {
    Some(match deck {
        "porfiry" => "## Porfiry (",
        "porfiry-v1" => "## Porfiry v1",
        "amber-steel-worlds" => "## Amber/Steel",
        "circle-of-life-worlds" => "## Circle of Life",
        _ => return None,
    })
}

/// (row label prefix, column label) of a deck in the playbook's matchup table
fn table(deck: &str) -> Option<(&'static str, &'static str)> {
    Some(match deck {
        "porfiry" => ("Porfiry", "Porfiry"),
        "porfiry-v1" => ("Porfiry v1", "Porfiry v1"),
        "amber-steel-worlds" => ("Amber/Steel", "Amber/Steel"),
        "circle-of-life-worlds" => ("Circle of Life", "Circle of Life"),
        _ => return None,
    })
}

fn mention(deck: &str) -> &'static [&'static str] {
    match deck {
        "porfiry" => &["Porfiry (", "Porfiry,", "Porfiry.", "beats Porfiry", "against Porfiry"],
        "porfiry-v1" => &["Porfiry v1"],
        "amber-steel-worlds" => &["Amber/Steel"],
        "circle-of-life-worlds" => &["Circle of Life"],
        _ => &[],
    }
}

/// re.sub(r"\*\*|`", "", t)
fn unmark(t: &str) -> String {
    t.replace("**", "").replace('`', "")
}

/// matchup._clean: unmark, strip, capitalise the first letter
fn clean(t: &str) -> String {
    let t = unmark(t);
    let t = t.trim();
    let mut c = t.chars();
    match c.next() {
        Some(f) => f.to_uppercase().collect::<String>() + c.as_str(),
        None => String::new(),
    }
}

/// The text of a deck's section (from its heading up to the next "## "), or None.
fn section<'a>(text: &'a str, deck: Option<&str>) -> Option<&'a str> {
    let head = heading(deck?)?;
    let i = text.find(head)?;
    let sec = &text[i..];
    Some(match sec.find("\n## ") {
        Some(j) => &sec[..j],
        None => sec,
    })
}

/// The section's bullets, with indented continuation lines joined on.
fn bullets(sec: &str) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let mut cur = false;
    for line in sec.lines().skip(1) {
        if let Some(rest) = line.strip_prefix("- ") {
            out.push(rest.trim().to_string());
            cur = true;
        } else if cur && line.starts_with("  ") && !line.trim().is_empty() {
            let last = out.last_mut().unwrap();
            last.push(' ');
            last.push_str(line.trim());
        } else {
            cur = false;
        }
    }
    out
}

/// advise.playbook_tips: the first `limit` bullets of the deck's section.
pub fn playbook_tips(text: &str, deck: Option<&str>, limit: usize) -> Vec<String> {
    match section(text, deck) {
        Some(sec) => bullets(sec).iter().take(limit).map(|t| unmark(t)).collect(),
        None => vec![],
    }
}

/// matchup.sections: {label: text} for the bold-labelled bullets ("" for unlabelled), first wins.
fn sections(text: &str, deck: Option<&str>) -> Vec<(String, String)> {
    let Some(sec) = section(text, deck) else { return vec![] };
    let mut out: Vec<(String, String)> = Vec::new();
    for b in bullets(sec) {
        // re.match(r"\*\*([^*]+?):?\*\*:?\s*(.*)", b)
        let (label, body) = match b.strip_prefix("**").and_then(|r| {
            let end = r.find('*')?;
            if end == 0 || !r[end..].starts_with("**") {
                return None;
            }
            let body = r[end + 2..].strip_prefix(':').unwrap_or(&r[end + 2..]);
            Some((r[..end].trim_end_matches(':').to_string(), body.trim_start().to_string()))
        }) {
            Some(x) => x,
            None => (String::new(), b.clone()),
        };
        if !out.iter().any(|(l, _)| *l == label) {
            out.push((label, clean(&body)));
        }
    }
    out
}

fn sec_get<'a>(s: &'a [(String, String)], k: &str) -> Option<&'a str> {
    s.iter().find(|(l, _)| l == k).map(|(_, t)| t.as_str()).filter(|t| !t.is_empty())
}

/// matchup.win_rate: the matchup table's cell for my_deck (row) against opp_deck (column).
fn win_rate(text: &str, my_deck: Option<&str>, opp_deck: &str) -> Option<String> {
    let (want, _) = table(my_deck?)?;
    let (_, col) = table(opp_deck)?;
    let rows: Vec<&str> = text.lines().filter(|l| l.starts_with('|')).collect();
    let cells = |r: &str| -> Vec<String> { r.trim_matches('|').split('|').map(|c| c.trim().to_string()).collect() };
    let cols = cells(rows.first()?);
    let j = cols.iter().position(|c| c == col)?;
    for r in rows.iter().skip(2) {
        let c = cells(r);
        let label = &c[0];
        if label == want || (label.starts_with(&format!("{want} ")) && !label.starts_with("Porfiry v1")) {
            return c.get(j).filter(|x| !x.is_empty()).cloned();
        }
    }
    None
}

/// re.split(r"(?<=[.!?])\s+", text), keeping the sentences that name the opponent
fn sentences_about(text: &str, opp: &str) -> String {
    let keys = mention(opp);
    let mut sents: Vec<String> = Vec::new();
    let mut cur = String::new();
    let mut chars = text.chars().peekable();
    while let Some(ch) = chars.next() {
        cur.push(ch);
        if matches!(ch, '.' | '!' | '?') && chars.peek().is_some_and(|c| c.is_whitespace()) {
            while chars.peek().is_some_and(|c| c.is_whitespace()) {
                chars.next();
            }
            sents.push(std::mem::take(&mut cur));
        }
    }
    sents.push(cur);
    sents.into_iter().filter(|s| keys.iter().any(|k| s.contains(k))).collect::<Vec<_>>().join(" ")
}

/// matchup.dig_for: library cards the opening-hand model rates highest (cost 4 or less).
fn dig_for(g: &Game, me: u8, weights: &[(String, f64)]) -> Option<Value> {
    if weights.is_empty() {
        return None;
    }
    let pl = g.pl(me);
    let have: Vec<&str> = pl.hand.iter().chain(&pl.play).map(|&u| g.c(u).d.id).collect();
    let lib: Vec<&str> = pl.deck.iter().map(|&u| g.c(u).d.id).collect();
    let mut good: Vec<(f64, &str)> = weights
        .iter()
        .filter(|(c, w)| {
            lib.contains(&c.as_str()) && !have.contains(&c.as_str()) && *w > 0.01 && card_def(c).is_some_and(|d| d.cost <= 4)
        })
        .map(|(c, w)| (*w, c.as_str()))
        .collect();
    if good.is_empty() {
        return None;
    }
    good.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let top: Vec<String> =
        good.iter().rev().take(3).map(|(w, c)| format!("{} ({w:+.2})", full_name(c))).collect();
    Some(json!({"topic": "Early cards to find",
                "text": format!("Rated highest by the learned opening-hand model: {}.", top.join(", "))}))
}

/// matchup.matchup_tips(my_deck, opp_deck, phase, weights, g, me).
pub fn matchup_tips(text: &str, my_deck: Option<&str>, opp: Option<&str>, mulligan: bool, weights: &[(String, f64)], pos: Pos) -> Vec<Value> {
    let mine = sections(text, my_deck);
    let theirs = opp.map(|o| sections(text, Some(o))).unwrap_or_default();
    let mut tips: Vec<Value> = Vec::new();
    let tip = |t: &str, x: &str| json!({"topic": t, "text": x});
    if let Some(o) = opp {
        if let Some(wr) = win_rate(text, my_deck, o) {
            let md = my_deck.unwrap_or("None");
            tips.push(tip("Sim matchup", &format!("{md} won {wr} vs {o} in the sims (34 games, about ±17 points).")));
        }
        let both = format!("{} {}", sec_get(&mine, "Matchups").unwrap_or(""), sec_get(&mine, "").unwrap_or(""));
        let about = sentences_about(&both, o);
        if !about.is_empty() {
            tips.push(tip("Matchup notes", &about));
        }
        if let Some(t) = sec_get(&theirs, "Plan") {
            tips.push(tip("Their plan", t));
        }
        if let Some(t) = sec_get(&theirs, "Strongest cards when played") {
            tips.push(tip("Their best cards", t));
        }
    } else if my_deck.is_some_and(|d| !d.is_empty()) {
        tips.push(tip("Opponent", "Deck not identified yet: pick it under Settings for matchup-specific tips and mulligan."));
    }
    if mulligan {
        if let Some(t) = sec_get(&mine, "Mulligan (learned)") {
            tips.push(tip("Mulligan lessons", t));
        }
    } else {
        for k in ["Plan", "Best early plays (by your turn 4)", "Best early plays", "Don't ink", "Fine to ink"] {
            if let Some(t) = sec_get(&mine, k) {
                if tips.len() < 8 {
                    tips.push(tip(k.split(" (").next().unwrap(), t));
                }
            }
        }
    }
    let (g, me) = pos;
    if mulligan || g.pl(me).turns_taken <= 3 {
        if let Some(t) = dig_for(g, me, weights) {
            tips.push(t);
        }
    }
    tips
}
