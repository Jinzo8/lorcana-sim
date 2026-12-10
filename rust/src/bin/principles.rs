//! Short sim tests of fundamentals.md principles 11 and 12 with the Rust bots.
//!
//!   principles <bot> <deck-a> <deck-b> <games> <seed> <mode-a> <mode-b> [--threads N] > out.jsonl
//!
//! mode: "base" (the bot as is), "chfirst" (when the bot picks a quest while it still has a challenge it
//! would make, it makes the challenge first), "qfirst" (when the bot picks a challenge while it still has a
//! quest it would make with another character, it quests first). Seat 0 plays deck-a; play order alternates
//! by game. One JSON line per game: winner, per-seat counts, and per-turn records for principle 11:
//! [seat, own turn, questable chars, of them the opponent's board could banish if they quested, quests made,
//!  own board lore, opp board lore, own lore, opp lore].

use std::cell::RefCell;
use std::rc::Rc;
use std::sync::{Arc, Mutex};

use lorcana::abilities as ab;
use lorcana::bot::human::{bot_config, HumanPolicy};
use lorcana::cards::{deck, CardType};
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Action, Game, Uid};
use serde_json::json;

#[derive(Clone, Copy, PartialEq)]
enum Mode {
    Base,
    ChFirst,
    QFirst,
    /// payoff-seeking layer: finish a board-wipe pair (pinger then damaged-payoff) and the Retro Evolution
    /// Device -> The Leviathan line when they are reachable this turn, and don't ink their pieces
    Combo,
    /// Combo plus principle 15: when the bot would end the turn with quests left and no wipe or Leviathan
    /// line is in hand, quest anyway (waiting only pays if something is coming)
    ComboPush,
}

#[derive(Default)]
struct Stats {
    turns: Vec<[i32; 9]>,
    quests: i32,
    challenges: i32,
    reorders: i32,
    /// turns where both a quest and a challenge happened, and of those where a quest came before a challenge
    mixed_turns: i32,
    quest_before_ch: i32,
}

struct Wrap {
    inner: HumanPolicy,
    mode: Mode,
    st: Rc<RefCell<Stats>>,
    turn: i32,
    seq: Vec<u8>,
    want_lev: bool,
    finisher_next: bool,
    cst: Rc<RefCell<ComboStats>>,
}

#[derive(Default)]
struct ComboStats {
    wipes: i32,
    wipe_kills: i32,
    lev_lines: i32,
    ink_saved: i32,
    dev_lev: i32,
    dev_wasted: i32,
    olaf_held: i32,
}

const PINGER: &str = "Malicious, Mean, and Scary";
const WITHER: &str = "To Wither a Flower";
const PHILLIP: &str = "Prince Phillip";
const LEV: &str = "The Leviathan";
const REVD: &str = "Retro Evolution Device";

fn name_of(g: &Game, u: Uid) -> &'static str {
    g.c(u).d.name
}

fn in_hand(g: &Game, p: u8, n: &str) -> bool {
    g.pl(p).hand.iter().any(|&u| name_of(g, u) == n)
}

fn act_named(g: &Game, actions: &[Action], n: &str, play_only: bool) -> Option<usize> {
    actions.iter().position(|a| match a {
        Action::Play(u) | Action::Shift(u, ..) => name_of(g, *u) == n,
        Action::Ability(u, ..) | Action::GenAbility(u, _) => !play_only && name_of(g, *u) == n,
        _ => false,
    })
}

/// Cost to play the damaged-payoff from hand now (Phillip shifts for 6 onto a Prince Phillip in play).
fn finisher_cost(g: &Game, p: u8, n: &str) -> i32 {
    if n == PHILLIP && g.chars(p).iter().any(|&u| name_of(g, u) == PHILLIP) {
        return 6;
    }
    g.pl(p).hand.iter().find(|&&u| name_of(g, u) == n).map_or(99, |&u| g.c(u).d.cost)
}

/// Opposing characters banished (count, total cost) by `ping` extra damage then the finisher.
fn wipe_value(g: &Game, p: u8, ping: i32, fin: &str) -> (i32, i32) {
    let o = 1 - p;
    let (mut n, mut c) = (0, 0);
    for u in g.chars(o) {
        let dmg = g.c(u).damage + ping;
        let left = ab::willpower(g, u) - dmg;
        let dies = left <= 0 || (dmg > 0 && (fin == PHILLIP || (fin == WITHER && left <= 2)));
        if dies {
            n += 1;
            c += g.c(u).d.cost;
        }
    }
    (n, c)
}

fn board_lore(g: &Game, p: u8) -> i32 {
    g.chars(p).iter().map(|&u| ab::lore_value(g, u)).sum()
}

/// Could any of `by`'s characters banish `t` in a challenge (if `t` were exerted)?
fn banishable(g: &Game, by: u8, t: Uid) -> bool {
    let left = ab::willpower(g, t) - g.c(t).damage;
    let ev = ab::has_evasive(g, t);
    g.chars(by).iter().any(|&m| {
        (!ev || ab::has_evasive(g, m) || ab::has_alert(g, m)) && ab::challenge_damage(g, m, true) >= left
    })
}

impl Wrap {
    /// The payoff-seeking layer: Some(action index) when a combo step should override the bot.
    fn combo(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<usize> {
        let ink = g.ink_available(p);
        // The Leviathan through Retro Evolution Device: banish a cost-8+ character (not another Leviathan) and play
        // The Leviathan free. Its banish needs 2 cards put in your discard this turn and the banished character is
        // one, so first make a play that puts a card there; if none is possible and they have characters, wait.
        if in_hand(g, p, LEV) && g.chars(p).iter().any(|&u| g.c(u).d.cost >= 8 && name_of(g, u) != LEV) {
            if let Some(r) = act_named(g, actions, REVD, false).filter(|&i| !matches!(actions[i], Action::Play(_))) {
                if g.pl(p).discarded_turn < 1 {
                    if let Some(j) = self.discard_play(g, p, actions, ink - 1) {
                        return Some(j);
                    }
                    if !g.chars(1 - p).is_empty() {
                        return None;
                    }
                }
                self.want_lev = true;
                self.cst.borrow_mut().lev_lines += 1;
                return Some(r);
            }
        }
        if in_hand(g, p, LEV) && !g.pl(p).play.iter().any(|&u| name_of(g, u) == REVD) {
            if let Some(i) = act_named(g, actions, REVD, true) {
                return Some(i);
            }
        }
        // Board wipe: the finisher right after the pinger, or the pair when it banishes enough.
        for fin in [WITHER, PHILLIP] {
            if !in_hand(g, p, fin) {
                continue;
            }
            let fc = finisher_cost(g, p, fin);
            let fi = act_named(g, actions, fin, true);
            if self.finisher_next {
                if let Some(i) = fi {
                    self.finisher_next = false;
                    let (n, _) = wipe_value(g, p, 0, fin);
                    self.cst.borrow_mut().wipe_kills += n;
                    return Some(i);
                }
            }
            if let Some(pi) = act_named(g, actions, PINGER, true) {
                let (n, c) = wipe_value(g, p, 1, fin);
                if ink >= 3 + fc && (n >= 2 || c >= 5) {
                    self.finisher_next = true;
                    self.cst.borrow_mut().wipes += 1;
                    return Some(pi);
                }
            }
            if let Some(i) = fi {
                let (n, c) = wipe_value(g, p, 0, fin);
                if n >= 2 || c >= 5 {
                    self.cst.borrow_mut().wipes += 1;
                    self.cst.borrow_mut().wipe_kills += n;
                    return Some(i);
                }
            }
        }
        self.finisher_next = false;
        None
    }

    /// Is a board-changing play in hand (a wipe pair or the Leviathan line)?
    fn coming(&self, g: &Game, p: u8) -> bool {
        (in_hand(g, p, PINGER) && (in_hand(g, p, WITHER) || in_hand(g, p, PHILLIP)))
            || (in_hand(g, p, LEV) && (in_hand(g, p, REVD) || g.pl(p).play.iter().any(|&u| name_of(g, u) == REVD)))
    }

    /// A play costing at most `budget` that puts a card into our discard: an action (it goes there once
    /// resolved) or a character whose play effect discards.
    fn discard_play(&self, g: &Game, _p: u8, actions: &[Action], budget: i32) -> Option<usize> {
        let fits = |u: Uid| {
            let d = g.c(u).d;
            (d.ctype == CardType::Action && d.cost <= budget)
                || (d.ctype == CardType::Character && d.cost <= budget && d.text.contains("choose and discard"))
        };
        actions
            .iter()
            .enumerate()
            .filter(|(_, a)| matches!(a, Action::Play(u) if fits(*u)))
            .min_by_key(|(_, a)| if let Action::Play(u) = a { g.c(*u).d.cost } else { 0 })
            .map(|(j, _)| j)
    }

    /// The Device would bring in The Leviathan with its banish turned off while they have characters.
    fn wasted_device(&self, g: &Game, p: u8, a: &Action) -> bool {
        wasted_device(g, p, a)
    }
}

fn wasted_device(g: &Game, p: u8, a: &Action) -> bool {
    {
        matches!(a, Action::Ability(u, ..) | Action::GenAbility(u, _) if name_of(g, *u) == REVD)
            && in_hand(g, p, LEV)
            && g.pl(p).discarded_turn < 1
            && !g.chars(1 - p).is_empty()
    }
}

impl Wrap {

    /// Combo pieces not to ink while their partner is in hand.
    fn keep(&self, g: &Game, p: u8, u: Uid) -> bool {
        let n = name_of(g, u);
        let fin = in_hand(g, p, WITHER) || in_hand(g, p, PHILLIP);
        (n == PINGER && fin)
            || ((n == WITHER || n == PHILLIP) && in_hand(g, p, PINGER))
            || ((n == REVD || n == "Olaf") && in_hand(g, p, LEV))
            // a payoff stays out of the inkwell unless it's a spare copy
            || (std::env::var("ABL_INK").is_err() && n == "Olaf" && g.pl(p).hand.iter().filter(|&&h| name_of(g, h) == "Olaf").count() < 2)
    }

    fn close_turn(&mut self) {
        if self.seq.contains(&b'q') && self.seq.contains(&b'c') {
            let mut st = self.st.borrow_mut();
            st.mixed_turns += 1;
            let fq = self.seq.iter().position(|&x| x == b'q').unwrap();
            let lc = self.seq.iter().rposition(|&x| x == b'c').unwrap();
            if fq < lc {
                st.quest_before_ch += 1;
            }
        }
        self.seq.clear();
    }

    fn re_ask(&mut self, g: &Game, p: u8, actions: &[Action], keep: impl Fn(&Action) -> bool) -> Option<usize> {
        let sub: Vec<Action> = actions.iter().filter(|a| keep(a)).cloned().collect();
        if sub.is_empty() {
            return None;
        }
        let i = self.inner.choose_action(g, p, &sub);
        actions.iter().position(|a| *a == sub[i])
    }
}

impl Policy for Wrap {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }

    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if g.turn != self.turn {
            self.close_turn();
            self.turn = g.turn;
            let o = 1 - p;
            let questable: Vec<Uid> = g.chars(p).into_iter().filter(|&u| g.is_dry(u) && !g.c(u).exerted).collect();
            let covered = questable.iter().filter(|&&u| banishable(g, o, u)).count() as i32;
            self.st.borrow_mut().turns.push([
                p as i32,
                g.pl(p).turns_taken,
                questable.len() as i32,
                covered,
                0,
                board_lore(g, p),
                board_lore(g, o),
                g.pl(p).lore,
                g.pl(o).lore,
            ]);
        }
        let mut i = if matches!(self.mode, Mode::Combo | Mode::ComboPush) {
            match self.combo(g, p, actions) {
                Some(j) => j,
                None => {
                    let i0 = self.inner.choose_action(g, p, actions);
                    match actions[i0] {
                        Action::Ink(u) if self.keep(g, p, u) => {
                            let alt = self.re_ask(g, p, actions, |a| !matches!(a, Action::Ink(v) if *v == u));
                            if alt.is_some() {
                                self.cst.borrow_mut().ink_saved += 1;
                            }
                            alt.unwrap_or(i0)
                        }
                        Action::End if self.mode == Mode::ComboPush && !self.coming(g, p) => actions
                            .iter()
                            .enumerate()
                            .filter(|(_, a)| matches!(a, Action::Quest(_)))
                            .max_by_key(|(_, a)| if let Action::Quest(u) = a { ab::lore_value(g, *u) } else { 0 })
                            .map_or(i0, |(j, _)| j),
                        // its lore loss is wasted on an opponent with 0-1 lore, unless it's the Device's body now
                        Action::Play(u)
                            if name_of(g, u) == "Olaf"
                                && std::env::var("ABL_LOW").is_err()
                                && g.pl(1 - p).lore < 2
                                && !(in_hand(g, p, LEV) && g.pl(p).play.iter().any(|&x| name_of(g, x) == REVD)) =>
                        {
                            let alt = self.re_ask(g, p, actions, |a| !matches!(a, Action::Play(v) if name_of(g, *v) == "Olaf"));
                            if alt.is_some() {
                                self.cst.borrow_mut().olaf_held += 1;
                            }
                            alt.unwrap_or(i0)
                        }
                        ref a if self.wasted_device(g, p, a) => {
                            let alt = self.re_ask(g, p, actions, |b| !wasted_device(g, p, b));
                            alt.unwrap_or(i0)
                        }
                        _ => i0,
                    }
                }
            }
        } else {
            self.inner.choose_action(g, p, actions)
        };
        match (&actions[i], self.mode) {
            (Action::Quest(_), Mode::ChFirst) if actions.iter().any(|a| matches!(a, Action::Challenge(..))) => {
                if let Some(j) = self.re_ask(g, p, actions, |a| !matches!(a, Action::Quest(_))) {
                    if matches!(actions[j], Action::Challenge(..)) {
                        i = j;
                        self.st.borrow_mut().reorders += 1;
                    }
                }
            }
            (Action::Challenge(att, _), Mode::QFirst) => {
                let att = *att;
                if let Some(j) = self.re_ask(g, p, actions, |a| {
                    matches!(a, Action::End) || matches!(a, Action::Quest(q) if *q != att)
                }) {
                    if matches!(actions[j], Action::Quest(_)) {
                        i = j;
                        self.st.borrow_mut().reorders += 1;
                    }
                }
            }
            _ => {}
        }
        if matches!(self.mode, Mode::Combo | Mode::ComboPush | Mode::Base) {
            if let Action::Ability(u, ..) | Action::GenAbility(u, _) = actions[i] {
                if name_of(g, u) == REVD && in_hand(g, p, LEV) {
                    let w = self.wasted_device(g, p, &actions[i]);
                    let mut c = self.cst.borrow_mut();
                    c.dev_lev += 1;
                    c.dev_wasted += w as i32;
                }
            }
        }
        match actions[i] {
            Action::Quest(_) => {
                let mut st = self.st.borrow_mut();
                st.quests += 1;
                if let Some(t) = st.turns.last_mut() {
                    t[4] += 1;
                }
                self.seq.push(b'q');
            }
            Action::Challenge(..) => {
                self.st.borrow_mut().challenges += 1;
                self.seq.push(b'c');
            }
            _ => {}
        }
        i
    }

    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        if kind == "dino_banish" && matches!(self.mode, Mode::Combo | Mode::ComboPush) && !self.want_lev {
            let pairs = info.pairs.unwrap_or(&[]);
            let same = |u: Uid| pairs.iter().filter(|x| x.0 == u).all(|x| name_of(g, x.1) == name_of(g, u));
            let ok: Vec<usize> =
                (0..options.len()).filter(|&i| matches!(options[i], Choice::Card(u) if !same(u))).collect();
            if !ok.is_empty() && ok.len() < options.len() {
                let i = self.inner.choose(g, p, kind, options, info);
                if i.is_some_and(|i| !ok.contains(&i)) {
                    return Some(ok[0]);
                }
                return i;
            }
        }
        if self.want_lev {
            let card = |c: &Choice| if let Choice::Card(u) = c { Some(*u) } else { None };
            if kind == "dino_banish" {
                let pick = options
                    .iter()
                    .enumerate()
                    .filter_map(|(i, c)| card(c).map(|u| (i, u)))
                    .filter(|&(_, u)| g.c(u).d.cost >= 8 && name_of(g, u) != LEV)
                    .min_by_key(|&(_, u)| g.c(u).d.lore);
                if let Some((i, _)) = pick {
                    return Some(i);
                }
            }
            if kind == "dino_play" {
                self.want_lev = false;
                if let Some(i) = options.iter().position(|c| card(c).is_some_and(|u| name_of(g, u) == LEV)) {
                    return Some(i);
                }
            }
        }
        self.inner.choose(g, p, kind, options, info)
    }

    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        self.inner.decide(g, p, kind, default, uid)
    }
}

fn mode(s: &str) -> Mode {
    match s {
        "base" => Mode::Base,
        "chfirst" => Mode::ChFirst,
        "qfirst" => Mode::QFirst,
        "combo" => Mode::Combo,
        "combopush" => Mode::ComboPush,
        _ => panic!("mode: base, chfirst or qfirst"),
    }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let bot = a[1].clone();
    let decks = [deck(&a[2]).expect("deck a"), deck(&a[3]).expect("deck b")];
    let n: u64 = a[4].parse().unwrap();
    let seed: u64 = a[5].parse().unwrap();
    let modes = [mode(&a[6]), mode(&a[7])];
    let threads = a
        .iter()
        .position(|x| x == "--threads")
        .and_then(|i| a.get(i + 1))
        .and_then(|t| t.parse().ok())
        .unwrap_or(4usize);
    let next = Arc::new(Mutex::new(0u64));
    let out = Arc::new(Mutex::new(()));
    let decks = Arc::new(decks);
    let hs: Vec<_> = (0..threads)
        .map(|_| {
            let (next, out, decks, bot) = (next.clone(), out.clone(), decks.clone(), bot.clone());
            std::thread::spawn(move || loop {
                let k = {
                    let mut x = next.lock().unwrap();
                    let k = *x;
                    *x += 1;
                    k
                };
                if k >= n {
                    break;
                }
                let gs = seed + k;
                let sts: [Rc<RefCell<Stats>>; 2] = Default::default();
                let csts: [Rc<RefCell<ComboStats>>; 2] = Default::default();
                let mk = |s: usize| -> Box<dyn Policy> {
                    Box::new(Wrap {
                        inner: HumanPolicy::new(bot_config(&bot).unwrap(), gs * 2 + s as u64),
                        mode: modes[s],
                        st: sts[s].clone(),
                        turn: -1,
                        seq: Vec::new(),
                        want_lev: false,
                        finisher_next: false,
                        cst: csts[s].clone(),
                    })
                };
                let mut g = Game::new([&decks[0], &decks[1]], [mk(0), mk(1)], gs, Some((k % 2) as u8));
                let w = g.play_game();
                drop(g);
                let s: Vec<_> = sts
                    .iter()
                    .zip(csts.iter())
                    .map(|(s, c)| {
                        let s = s.borrow();
                        let c = c.borrow();
                        json!({"q": s.quests, "c": s.challenges, "re": s.reorders, "mixed": s.mixed_turns,
                               "qbc": s.quest_before_ch, "turns": s.turns,
                               "wipes": c.wipes, "wipe_kills": c.wipe_kills, "lev": c.lev_lines, "ink_saved": c.ink_saved,
                               "dev_lev": c.dev_lev, "dev_wasted": c.dev_wasted, "olaf_held": c.olaf_held})
                    })
                    .collect();
                let line = json!({"g": k, "first": k % 2, "winner": w, "seats": s});
                let _l = out.lock().unwrap();
                println!("{line}");
            })
        })
        .collect();
    for h in hs {
        h.join().unwrap();
    }
}
