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
use lorcana::cards::deck;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Action, Game, Uid};
use serde_json::json;

#[derive(Clone, Copy, PartialEq)]
enum Mode {
    Base,
    ChFirst,
    QFirst,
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
        let mut i = self.inner.choose_action(g, p, actions);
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
                let mk = |s: usize| -> Box<dyn Policy> {
                    Box::new(Wrap {
                        inner: HumanPolicy::new(bot_config(&bot).unwrap(), gs * 2 + s as u64),
                        mode: modes[s],
                        st: sts[s].clone(),
                        turn: -1,
                        seq: Vec::new(),
                    })
                };
                let mut g = Game::new([&decks[0], &decks[1]], [mk(0), mk(1)], gs, Some((k % 2) as u8));
                let w = g.play_game();
                drop(g);
                let s: Vec<_> = sts
                    .iter()
                    .map(|s| {
                        let s = s.borrow();
                        json!({"q": s.quests, "c": s.challenges, "re": s.reorders, "mixed": s.mixed_turns,
                               "qbc": s.quest_before_ch, "turns": s.turns})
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
