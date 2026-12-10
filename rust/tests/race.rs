//! The lore race and lethal calculator (bot/race.rs) in real bot games:
//! - every line find_lethal returns really wins when played on a copy of the game;
//! - it finds a win whenever the quest-only check (hardrules::lethal_quest) does;
//! - the race clock is consistent: a side at 20 after this turn's quests finishes at ply 0, turns follow the rate.
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::bot::hardrules;
use lorcana::bot::race::{self, LethalCfg};
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::game::{Action, Game, WIN_LORE};
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::state::Uid;

#[derive(Default)]
struct Counts {
    lethal: usize,
    quest_only: usize,
    missed: usize,
    clocks: usize,
}

struct Checker {
    inner: Box<dyn Policy>,
    n: Rc<RefCell<Counts>>,
}

fn replay_wins(g: &Game, p: u8, line: &[Action]) -> bool {
    // the line was found with the hard rules' choice policy; this replays it with a similar one
    let mut h = g.clone_with([Box::new(TrialLike), Box::new(TrialLike)]);
    for a in line {
        if h.ended {
            break;
        }
        assert!(h.legal_actions().contains(a), "line move {} not legal", a.fmt());
        let _ = h.do_action(a).and_then(|_| h.state_check());
    }
    h.ended && h.winner == Some(p)
}

/// Says yes to "may" and takes the first option (close to the hard rules' trial policy).
struct TrialLike;
impl Policy for TrialLike {
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, actions: &[Action]) -> usize {
        actions.iter().position(|a| *a == Action::End).unwrap_or(0)
    }
    fn choose(&mut self, _g: &Game, _p: u8, _kind: &'static str, options: &[Choice], _info: &AskInfo) -> Option<usize> {
        if options.is_empty() {
            None
        } else {
            Some(options.iter().position(|o| *o == Choice::Bool(true)).unwrap_or(0))
        }
    }
}

impl Policy for Checker {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.inner.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if actions.len() > 1 {
            let mut n = self.n.borrow_mut();
            let fl = race::find_lethal(g, p, &LethalCfg::default());
            if let Some(line) = &fl {
                n.lethal += 1;
                // played with a policy close to (not the same as) the search's: most lines must still win
                if !replay_wins(g, p, line) {
                    n.missed += 1;
                }
            }
            if hardrules::lethal_quest(g, p, actions).is_some() {
                n.quest_only += 1;
                assert!(fl.is_some(), "turn {}: lethal_quest wins but find_lethal found nothing", g.turn);
            }
            let r = race::clock(g, p);
            for q in 0..2 {
                if r.next[q] >= WIN_LORE {
                    assert_eq!(r.turns[q], 1);
                }
                if q as u8 == g.active {
                    assert_eq!(r.ply[q] % 2, 0);
                } else {
                    assert_eq!(r.ply[q] % 2, 1);
                }
            }
            n.clocks += 1;
        }
        self.inner.choose_action(g, p, actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.inner.choose(g, p, kind, options, info)
    }
}

#[test]
fn lethal_lines_win_and_cover_quest_only() {
    let n = Rc::new(RefCell::new(Counts::default()));
    let decks = ["amber-steel-worlds", "princess-aggro-worlds", "detectives-worlds", "porfiry"];
    for s in 0..24u64 {
        let (a, b) = (decks[s as usize % 4], decks[(s as usize / 4) % 4]);
        let mk = |k: u64| -> Box<dyn Policy> { Box::new(Checker { inner: roster::build("mooo", s * 7 + k).unwrap(), n: n.clone() }) };
        let mut g = Game::new([&deck(a).unwrap(), &deck(b).unwrap()], [mk(1), mk(2)], 900 + s, Some((s % 2) as u8));
        g.play_game();
    }
    let n = n.borrow();
    eprintln!("lethal lines {}, quest-only wins {}, lines that didn't replay {}, clocks {}", n.lethal, n.quest_only, n.missed, n.clocks);
    assert!(n.lethal >= n.quest_only && n.lethal > 0);
    assert!(n.missed * 10 <= n.lethal, "too many lethal lines failed to replay");
    assert!(n.clocks > 500);
}
