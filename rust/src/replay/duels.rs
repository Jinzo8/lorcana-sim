//! advisor/duels.py: duels.ink snapshots -> advisor state (the JSON format advisor/state.py builds games from),
//! and .replay.gz files (a base snapshot plus JSON-Patch frames).

use std::io::Read;

use serde_json::{json, Map, Value};

use super::py::{as_str, get, get_or, int, list, obj, py_eq, truthy, Obj};
use super::registry as reg;

const KEYWORDS: [&str; 7] = ["bodyguard", "evasive", "rush", "ward", "support", "reckless", "alert"];

/// Card id from a duels.ink card object ("id", or the live socket's "definitionId"; may be wrapped as {"card": ..}).
pub fn card_id(c: &Value) -> Option<&str> {
    let c = match get(c, "card") {
        Some(x @ Value::Object(_)) => x,
        _ => c,
    };
    match c {
        Value::String(s) => Some(s),
        Value::Object(_) => as_str(get_or(c, "id").or_else(|| get_or(c, "definitionId"))),
        _ => None,
    }
}

/// Like card_id, but Python's `c.get("id") or c.get("definitionId")` may also be a non-string value.
fn card_id_val(c: &Value) -> Value {
    let c = match get(c, "card") {
        Some(x @ Value::Object(_)) => x,
        _ => c,
    };
    match c {
        Value::String(_) => c.clone(),
        Value::Object(_) => get_or(c, "id").or_else(|| get(c, "definitionId")).cloned().unwrap_or(Value::Null),
        _ => Value::Null,
    }
}

/// The name alias_by_name matches on, from a duels.ink card object.
pub fn card_name(c: &Value) -> String {
    if !c.is_object() {
        return String::new();
    }
    if let Some(n) = get_or(c, "fullName") {
        return n.as_str().unwrap_or("").to_string();
    }
    if truthy(get(c, "name")) && truthy(get(c, "title")) {
        return format!("{} - {}", as_str(get(c, "name")).unwrap_or(""), as_str(get(c, "title")).unwrap_or(""));
    }
    as_str(get(c, "name")).unwrap_or("").to_string()
}

const EFFECTS: [(&str, &str); 12] = [
    ("Rush", "kw:rush"),
    ("Evasive", "kw:evasive"),
    ("Ward", "kw:ward"),
    ("Bodyguard", "kw:bodyguard"),
    ("Reckless", "kw:reckless"),
    ("Alert", "kw:alert"),
    ("Support", "kw:support"),
    ("Challenger", "kw:challenger"),
    ("Resist", "kw:resist"),
    ("can_challenge_ready", "challenge_ready"),
    ("cannot_quest", "cant_quest"),
    ("cannot_challenge", "cant_challenge"),
];

fn or_val(c: &Value, k: &str, dflt: Value) -> Value {
    get_or(c, k).cloned().unwrap_or(dflt)
}

/// Stats for a card the sim doesn't implement, from a duels.ink card object (Python card_def).
pub fn card_def(c: &Value) -> Value {
    let mut d = Map::new();
    let name = get_or(c, "fullName").or_else(|| get_or(c, "name")).cloned().unwrap_or_else(|| card_id_val(c));
    d.insert("name".into(), name);
    d.insert("type".into(), get(c, "type").cloned().unwrap_or(json!("character")));
    d.insert("cost".into(), or_val(c, "cost", json!(0)));
    d.insert("inkable".into(), get(c, "inkable").cloned().unwrap_or(json!(true)));
    d.insert("strength".into(), or_val(c, "strength", json!(0)));
    d.insert("willpower".into(), or_val(c, "willpower", json!(0)));
    d.insert("lore".into(), or_val(c, "lore", json!(0)));
    d.insert("colors".into(), or_val(c, "colors", json!(["amber"])));
    d.insert("classifications".into(), or_val(c, "subtypes", json!([])));
    for a in list(c, "abilities") {
        let k = match get(a, "ability") {
            Some(Value::String(s)) => s.to_lowercase(),
            Some(Value::Null) | None => String::new(),
            Some(v) => v.to_string().to_lowercase(),
        };
        if KEYWORDS.contains(&k.as_str()) {
            d.insert(k, json!(true));
        } else if k == "challenger" || k == "resist" {
            d.insert(k, or_val(a, "value", json!(0)));
        } else if k == "shift" && get(a, "shiftCostType").map_or(true, |v| v == "ink") {
            d.insert("shift".into(), get(a, "value").cloned().unwrap_or(Value::Null));
        } else if k == "singer" {
            d.insert("singer".into(), get(a, "value").cloned().unwrap_or(Value::Null));
        }
    }
    if d["type"] == "action" && list(c, "subtypes").iter().any(|s| s == "Song") {
        d.insert("song".into(), json!(true));
    }
    Value::Object(d)
}

/// duels.ink turnNumber -> the sim's turn counter (replays carry the counted turn in _simTurn).
pub fn sim_turn(snap: &Value) -> Value {
    if let Some(t) = get_or(snap, "_simTurn") {
        return t.clone();
    }
    let n = get_or(snap, "turnNumber").map_or(1, |v| int(Some(v)));
    let first = get_or(snap, "firstPlayer").cloned().unwrap_or(json!(1));
    let cur = get_or(snap, "currentPlayer").cloned().unwrap_or_else(|| first.clone());
    json!(if py_eq(&cur, &first) { 2 * n - 1 } else { 2 * (n - 1) })
}

/// Seat index for a duels.ink player id: idx.get(pid)
fn seat_of(idx: &[(Value, i64); 2], pid: Option<&Value>) -> Option<i64> {
    let pid = pid?;
    // Python dict lookup: 1 == 1.0 == True hash alike
    idx.iter().find(|(k, _)| py_eq(k, pid)).map(|(_, s)| *s)
}

/// Map a duels.ink snapshot to the advisor format (Python to_state).
pub fn to_state(snap: &Value) -> Value {
    let me_id = get_or(snap, "viewingAs").cloned().unwrap_or(json!(1));
    let me_is_1 = py_eq(&me_id, &json!(1));
    let opp_id = if me_is_1 { json!(2) } else { json!(1) };
    let idx: [(Value, i64); 2] = if me_is_1 {
        [(me_id.clone(), 0), (opp_id.clone(), 1)]
    } else {
        [(me_id.clone(), 1), (opp_id.clone(), 0)]
    };
    let me = seat_of(&idx, Some(&me_id)).unwrap();
    let mut defs = Map::new();

    let mut note = |c: &Value, defs: &mut Map<String, Value>| -> Value {
        let cid = card_id_val(c);
        let c = match get(c, "card") {
            Some(x @ Value::Object(_)) => x,
            _ => c,
        };
        if let Some(s) = cid.as_str() {
            if !s.is_empty() && !reg::in_cards(s) && !reg::in_reprints(s) && !defs.contains_key(s) {
                if reg::alias_by_name(s, &card_name(c)).is_some() {
                    return cid;
                }
                defs.insert(s.to_string(), card_def(c));
            }
        }
        cid
    };

    let field_card = |c: &Value, defs: &mut Map<String, Value>, note: &mut dyn FnMut(&Value, &mut Map<String, Value>) -> Value| -> Value {
        let mut out = Map::new();
        out.insert("id".into(), note(c, defs));
        out.insert("ref".into(), get(c, "instanceId").cloned().unwrap_or(Value::Null));
        out.insert("exerted".into(), json!(truthy(get(c, "exerted"))));
        out.insert("damage".into(), or_val(c, "damage", json!(0)));
        out.insert("dry".into(), json!(!truthy(Some(get(c, "justPlayed").unwrap_or(&json!(false))))));
        let under: Vec<Value> = list(c, "cardsUnder")
            .iter()
            .filter(|u| truthy(Some(&card_id_val(u))))
            .map(|u| note(u, defs))
            .collect();
        out.insert("under".into(), Value::Array(under));
        let sm: i64 = list(c, "appliedEffects")
            .iter()
            .filter(|e| get(e, "type").map_or(false, |t| t == "strength_modifier"))
            .map(|e| get_or(e, "value").map_or(0, |v| int(Some(v))))
            .sum();
        out.insert("str_mod".into(), json!(sm));
        if let Some(at) = get_or(c, "locationInstanceId") {
            out.insert("at".into(), at.clone());
        }
        let mut eff = Vec::new();
        for e in list(c, "appliedEffects") {
            let key = as_str(get(e, "type")).and_then(|t| EFFECTS.iter().find(|x| x.0 == t)).map(|x| x.1);
            let dur = as_str(get(e, "duration"));
            if let (Some(key), Some(dur)) = (key, dur) {
                if dur == "until_end_of_turn" || dur == "until_start_of_next_turn" {
                    let until = if dur == "until_start_of_next_turn" {
                        seat_of(&idx, get(e, "expiresForPlayer")).map_or(Value::Null, |s| json!(s))
                    } else {
                        Value::Null
                    };
                    eff.push(json!({"key": key, "value": or_val(e, "value", json!(1)), "until": until}));
                }
            }
        }
        if !eff.is_empty() {
            out.insert("effects".into(), Value::Array(eff));
        }
        Value::Object(out)
    };

    let ink = |p: &Value, out: &mut Map<String, Value>| {
        let well = list(p, "inkwell");
        let ready = well
            .iter()
            .filter(|i| {
                let ex = match get(i, "exerted") {
                    Some(v) => truthy(Some(v)),
                    None => truthy(get(obj(i, "card"), "exerted")),
                };
                !ex
            })
            .count();
        out.insert("inkwell_count".into(), json!(well.len()));
        out.insert("ink_ready".into(), json!(ready));
    };

    let current = get(snap, "currentPlayer").cloned().unwrap_or(Value::Null);
    let inked = truthy(get(snap, "hasInkedThisTurn"));
    let mp = obj(snap, "myPlayer");
    let op = obj(snap, "opponent");
    let is_play = |c: &Value| match get(c, "type") {
        None | Some(Value::Null) => true,
        Some(t) => t == "character" || t == "location",
    };
    let play = |pp: &Value, defs: &mut Map<String, Value>, note: &mut dyn FnMut(&Value, &mut Map<String, Value>) -> Value| -> Vec<Value> {
        let mut v: Vec<Value> = Vec::new();
        for c in list(pp, "field") {
            if is_play(c) {
                v.push(field_card(c, defs, note));
            }
        }
        for c in list(pp, "items") {
            if truthy(Some(&card_id_val(c))) {
                v.push(field_card(c, defs, note));
            }
        }
        v
    };
    let discard = |pp: &Value, defs: &mut Map<String, Value>, note: &mut dyn FnMut(&Value, &mut Map<String, Value>) -> Value| -> Vec<Value> {
        list(pp, "discard").iter().filter(|c| truthy(Some(&card_id_val(c)))).map(|c| note(c, defs)).collect()
    };
    let played = |pp: &Value| -> usize {
        list(pp, "field")
            .iter()
            .filter(|c| {
                (match get(c, "type") {
                    None | Some(Value::Null) => true,
                    Some(t) => t == "character",
                }) && truthy(get(c, "justPlayed"))
            })
            .count()
    };

    let mut mine = Map::new();
    mine.insert("lore".into(), get(mp, "lore").cloned().unwrap_or(json!(0)));
    mine.insert("inked".into(), json!(inked && py_eq(&current, &me_id)));
    mine.insert("ink_drops".into(), get(mp, "inkDrops").cloned().unwrap_or(json!(0)));
    let hand: Vec<Value> = list(mp, "hand")
        .iter()
        .map(|c| {
            let id = note(c, &mut defs);
            json!({"id": id, "ref": get(c, "instanceId").cloned().unwrap_or(Value::Null)})
        })
        .collect();
    mine.insert("hand".into(), Value::Array(hand));
    mine.insert("deck_count".into(), get(mp, "deckCount").cloned().unwrap_or(json!(0)));
    let pl = play(mp, &mut defs, &mut note);
    mine.insert("play".into(), Value::Array(pl));
    let dc = discard(mp, &mut defs, &mut note);
    mine.insert("discard".into(), Value::Array(dc));
    ink(mp, &mut mine);
    if get(mp, "hand").is_none() && get(mp, "handCount").is_some() {
        mine.shift_remove("hand");
        mine.insert("hand_count".into(), get(mp, "handCount").cloned().unwrap_or(json!(0)));
    }
    if py_eq(&current, &me_id) {
        mine.insert("chars_played".into(), json!(played(mp)));
    }
    if truthy(get(mp, "deckOrder")) {
        let mut d: Vec<Value> = list(mp, "deckOrder").to_vec();
        d.reverse();
        mine.insert("deck".into(), Value::Array(d));
    }
    let mut theirs = Map::new();
    theirs.insert("lore".into(), get(op, "lore").cloned().unwrap_or(json!(0)));
    theirs.insert("inked".into(), json!(inked && py_eq(&current, &opp_id)));
    theirs.insert("ink_drops".into(), get(op, "inkDrops").cloned().unwrap_or(json!(0)));
    theirs.insert("hand_count".into(), get(op, "handCount").cloned().unwrap_or(json!(0)));
    theirs.insert("deck_count".into(), get(op, "deckCount").cloned().unwrap_or(json!(0)));
    let pl = play(op, &mut defs, &mut note);
    theirs.insert("play".into(), Value::Array(pl));
    let dc = discard(op, &mut defs, &mut note);
    theirs.insert("discard".into(), Value::Array(dc));
    ink(op, &mut theirs);
    if py_eq(&current, &opp_id) {
        theirs.insert("chars_played".into(), json!(played(op)));
    }
    let gate = obj(obj(snap, "turnGateState"), "cardsPutIntoDiscardThisTurn");
    for (pid, side) in [(&me_id, &mut mine), (&opp_id, &mut theirs)] {
        let k = py_str_key(pid);
        if truthy(get(gate, &k)) {
            side.insert("discarded_turn".into(), json!(int(get(gate, &k))));
        }
    }
    for (pid, side) in [(&me_id, &mut mine), (&opp_id, &mut theirs)] {
        let k = py_str_key(pid);
        if let Some(d) = get_or(obj(snap, "_discounts"), &k) {
            side.insert("discounts".into(), d.clone());
        }
    }
    let (p0, p1) = if seat_of(&idx, Some(&me_id)) == Some(0) { (mine, theirs) } else { (theirs, mine) };
    let status = get(snap, "status");
    let ms = obj(snap, "mulliganState");
    let phase = if status.map_or(false, |s| s == "mulligan") {
        if get(ms, "currentMulliganPlayer").map_or(false, |c| py_eq(c, &me_id)) && !truthy(get(ms, "myDone")) {
            "mulligan"
        } else {
            "wait"
        }
    } else if status.map_or(false, |s| s == "finished") {
        "finished"
    } else {
        "main"
    };
    let prompts: Vec<&Value> =
        list(snap, "pendingPrompts").iter().filter(|p| get(p, "player").map_or(false, |x| py_eq(x, &me_id))).collect();
    let fp = get_or(snap, "_firstPlayer").or_else(|| get(snap, "firstPlayer"));
    let mut state = Map::new();
    state.insert("me".into(), json!(me));
    state.insert("active".into(), json!(seat_of(&idx, Some(&current)).unwrap_or(me)));
    state.insert("first".into(), json!(seat_of(&idx, fp).unwrap_or(0)));
    state.insert("turn".into(), sim_turn(snap));
    state.insert("phase".into(), json!(phase));
    state.insert("players".into(), json!([p0, p1]));
    state.insert("cards".into(), Value::Object(defs));
    state.insert("game_id".into(), get(snap, "id").cloned().unwrap_or(Value::Null));
    if let Some(p) = prompts.first() {
        state.insert(
            "prompt".into(),
            json!({"type": get(p, "type").cloned().unwrap_or(Value::Null),
                   "message": get(p, "message").cloned().unwrap_or(Value::Null),
                   "source": get(p, "sourceAbility").cloned().unwrap_or(Value::Null)}),
        );
    }
    if truthy(get(snap, "pendingPrompts")) {
        state.insert("prompt_any".into(), json!(true));
    }
    if let Some(w) = get(snap, "winner") {
        if !w.is_null() {
            state.insert("winner".into(), seat_of(&idx, Some(w)).map_or(Value::Null, |s| json!(s)));
        }
    }
    if let Some(c) = get_or(obj(snap, "mulliganInks"), "opponentInks") {
        state.insert("opp_colors".into(), c.clone());
    }
    Value::Object(state)
}

/// str(pid) for a player id value
fn py_str_key(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Bool(true) => "True".into(),
        Value::Bool(false) => "False".into(),
        Value::Null => "None".into(),
        other => other.to_string(),
    }
}

// ---------------------------------------------------------------- replays
/// Apply JSON-Patch ops the way advisor/duels.py apply_patch does.
pub fn apply_patch(doc: &mut Value, ops: &[Value]) -> Result<(), String> {
    for op in ops {
        let path = as_str(get(op, "path")).ok_or("patch op without a path")?;
        let parts: Vec<String> = path.split('/').skip(1).map(|p| p.replace("~1", "/").replace("~0", "~")).collect();
        let Some((last, head)) = parts.split_last() else { return Err("empty patch path".into()) };
        let mut o = &mut *doc;
        for k in head {
            o = match o {
                Value::Array(a) => {
                    let i: usize = k.parse().map_err(|_| format!("bad index {k}"))?;
                    a.get_mut(i).ok_or("IndexError: list index out of range")?
                }
                Value::Object(m) => m.entry(k.clone()).or_insert_with(|| Value::Object(Map::new())),
                _ => return Err(format!("patch into a non-container at {path}")),
            };
        }
        let kind = as_str(get(op, "op")).unwrap_or("");
        let value = get(op, "value").cloned().unwrap_or(Value::Null);
        match o {
            Value::Array(a) => {
                if kind == "remove" {
                    let i: usize = last.parse().map_err(|_| format!("bad index {last}"))?;
                    if i >= a.len() {
                        return Err("IndexError: pop index out of range".into());
                    }
                    a.remove(i);
                } else if kind == "add" {
                    if last == "-" {
                        a.push(value);
                    } else {
                        let i: usize = last.parse().map_err(|_| format!("bad index {last}"))?;
                        a.insert(i.min(a.len()), value);
                    }
                } else {
                    let i: usize = last.parse().map_err(|_| format!("bad index {last}"))?;
                    *a.get_mut(i).ok_or("IndexError: list assignment index out of range")? = value;
                }
            }
            Value::Object(m) => {
                if kind == "remove" {
                    m.shift_remove(last.as_str());
                } else {
                    m.insert(last.clone(), value);
                }
            }
            _ => return Err(format!("patch into a non-container at {path}")),
        }
    }
    Ok(())
}

pub fn load_replay(path: &std::path::Path) -> Result<Value, String> {
    let raw = std::fs::read(path).map_err(|e| e.to_string())?;
    let text = if path.to_string_lossy().ends_with(".gz") {
        let mut s = String::new();
        flate2::read::GzDecoder::new(&raw[..]).read_to_string(&mut s).map_err(|e| e.to_string())?;
        s
    } else {
        String::from_utf8(raw).map_err(|e| e.to_string())?
    };
    serde_json::from_str(&text).map_err(|e| e.to_string())
}

/// `'s ([^']+?) you pay (\d+) less for the next character this turn` (re.search)
fn find_discount(msg: &str) -> Option<(String, i64)> {
    const TAIL: &str = " less for the next character this turn";
    let b = msg.as_bytes();
    let mut start = 0;
    while let Some(off) = msg[start..].find("'s ") {
        let s = start + off;
        let g0 = s + 3;
        let mut k = g0 + 1;
        // group: at least one char that is not "'", lazily extended
        while k <= b.len() {
            if !msg.is_char_boundary(k) {
                k += 1;
                continue;
            }
            if msg[g0..k].contains('\'') {
                break;
            }
            let rest = &msg[k..];
            if let Some(r) = rest.strip_prefix(" you pay ") {
                let nd = r.bytes().take_while(|c| c.is_ascii_digit()).count();
                if nd > 0 && r[nd..].starts_with(TAIL) {
                    return Some((msg[g0..k].to_string(), r[..nd].parse().unwrap_or(0)));
                }
            }
            k += 1;
        }
        start = s + 1;
    }
    None
}

/// `\(cost \d+ → \d+, ([^)]*)\)` (re.search): group 1
fn find_reduced(msg: &str) -> Option<String> {
    let mut start = 0;
    while let Some(off) = msg[start..].find("(cost ") {
        let s = start + off;
        let r = &msg[s + 6..];
        let n1 = r.bytes().take_while(|c| c.is_ascii_digit()).count();
        if n1 > 0 {
            if let Some(r2) = r[n1..].strip_prefix(" → ") {
                let n2 = r2.bytes().take_while(|c| c.is_ascii_digit()).count();
                if n2 > 0 {
                    if let Some(r3) = r2[n2..].strip_prefix(", ") {
                        if let Some(end) = r3.find(')') {
                            return Some(r3[..end].to_string());
                        }
                    }
                }
            }
        }
        start = s + 1;
    }
    None
}

pub struct Step<'a> {
    pub frame: &'a Value,
    /// log lines of the frame: [from, to) into the replay's logs
    pub logs: (usize, usize),
}

/// Python replay_steps: walks the frames, calling `snap(i, snapshot)` for the base snapshot (i = 0) and the
/// snapshot after each frame (i = k + 1); Python's "snapshot before frame k" is snapshot k. Returns the frames
/// with their log lines. `from` skips the callback for snapshots before it.
pub fn replay_steps<'a>(replay: &'a Value, from: usize, snap_cb: &mut dyn FnMut(usize, &Value)) -> Result<Vec<Step<'a>>, String> {
    let mut snap = get(replay, "baseSnapshot").cloned().ok_or("KeyError: 'baseSnapshot'")?;
    let logs = list(replay, "logs");
    let nlogs = logs.len();
    let mut nlog = get_or(replay, "baseSnapshotLogCount").map_or(0, |v| int(Some(v))) as usize;
    let mut turn_n: i64 = 0;
    let mut cur: Value = Value::Null;
    let mut first: Option<Value> = None;
    let mut disc: Vec<(Value, Vec<(String, i64)>)> = Vec::new();

    let mark = |s: &mut Value, turn_n: &mut i64, cur: &mut Value, first: &mut Option<Value>| {
        if get(s, "status").map_or(false, |x| x == "playing") && truthy(get(s, "currentPlayer")) {
            let cp = s["currentPlayer"].clone();
            if first.is_none() {
                *first = Some(cp.clone());
            }
            if !py_eq(&cp, cur) {
                *turn_n += 1;
                *cur = cp;
            }
        }
        if *turn_n != 0 {
            if let Value::Object(m) = s {
                m.insert("_simTurn".into(), json!(*turn_n));
                m.insert("_firstPlayer".into(), first.clone().unwrap_or(Value::Null));
            }
        }
    };

    mark(&mut snap, &mut turn_n, &mut cur, &mut first);
    if from == 0 {
        snap_cb(0, &snap);
    }
    let mut out = Vec::new();
    for (k, f) in list(replay, "frames").iter().enumerate() {
        apply_patch(&mut snap, list(f, "patch"))?;
        if let Value::Object(m) = &mut snap {
            m.shift_remove("_simTurn");
            m.shift_remove("_firstPlayer");
        }
        let t0 = turn_n;
        mark(&mut snap, &mut turn_n, &mut cur, &mut first);
        let upto = match get(f, "logCountAfter") {
            Some(v) if !v.is_null() => int(Some(v)) as usize,
            _ => nlog,
        };
        // discounts(snap, logs[nlog:upto], new_turn)
        if turn_n != t0 {
            disc.clear();
        }
        let cp = get(&snap, "currentPlayer").cloned().unwrap_or(Value::Null);
        let lo = nlog.min(nlogs);
        let hi = upto.min(nlogs).max(lo);
        for line in &logs[lo..hi] {
            let msg = as_str(get(line, "message")).unwrap_or("");
            if let Some((name, n)) = find_discount(msg) {
                if truthy(Some(&cp)) {
                    match disc.iter_mut().find(|(k, _)| py_eq(k, &cp)) {
                        Some((_, v)) => v.push((name.trim().to_string(), n)),
                        None => disc.push((cp.clone(), vec![(name.trim().to_string(), n)])),
                    }
                }
            }
            if let Some(g) = find_reduced(msg) {
                if let Some((_, v)) = disc.iter_mut().find(|(k, _)| py_eq(k, &cp)) {
                    let used: Vec<String> = g.split(',').map(|x| x.trim().to_string()).collect();
                    v.retain(|x| !used.contains(&x.0));
                }
            }
        }
        if let Value::Object(m) = &mut snap {
            m.shift_remove("_discounts");
            if disc.iter().any(|(_, v)| !v.is_empty()) {
                let mut d = Map::new();
                for (k, v) in disc.iter().filter(|(_, v)| !v.is_empty()) {
                    d.insert(py_str_key(k), json!(v.iter().map(|x| x.1).collect::<Vec<_>>()));
                }
                m.insert("_discounts".into(), Value::Object(d));
            }
        }
        if k + 1 >= from {
            snap_cb(k + 1, &snap);
        }
        out.push(Step { frame: f, logs: (lo, hi) });
        nlog = upto;
    }
    Ok(out)
}

/// `Obj` helper for building Python-ordered dicts.
pub fn obj_of(pairs: Vec<(&str, Value)>) -> Value {
    let mut m: Obj = Map::new();
    for (k, v) in pairs {
        m.insert(k.to_string(), v);
    }
    Value::Object(m)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn regexes() {
        assert_eq!(
            find_discount("Grandmother Willow's SMOOTH THE WAY you pay 1 less for the next character this turn"),
            Some(("SMOOTH THE WAY".into(), 1))
        );
        assert_eq!(find_reduced("plays X (cost 5 → 4, SMOOTH THE WAY)"), Some("SMOOTH THE WAY".into()));
    }
}

/// alias_by_name(cid, {"fullName": name}) (build_replay_game's pass over the log's card refs)
pub fn alias_by_name_ref(cid: &str, name: &str) {
    reg::alias_by_name(cid, name);
}
