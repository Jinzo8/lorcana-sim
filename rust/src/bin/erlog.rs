//! Readable decision log for a roster bot (any name roster::build takes, search included) in seat 0: hand, board,
//! chosen move and the other options at every decision. Usage: erlog <bot-a> <bot-b> <deck-a> <deck-b> <first-seed> <n-games>
use std::io::Write;

use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::game::Action;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Game, Uid};

fn nm(g: &Game, u: Uid) -> String {
    let d = g.c(u).d;
    format!("{}({})", d.full_name(), d.cost)
}

fn act(g: &Game, a: &Action) -> String {
    match a {
        Action::Ink(u) => format!("INK {}", nm(g, *u)),
        Action::Play(u) => format!("PLAY {}", nm(g, *u)),
        Action::Shift(u, t, _) => format!("SHIFT {} onto {}", nm(g, *u), nm(g, *t)),
        Action::Sing(u, s) => format!("SING {} by {}", nm(g, *u), s.iter().map(|x| nm(g, *x)).collect::<Vec<_>>().join("+")),
        Action::Quest(u) => format!("QUEST {}", nm(g, *u)),
        Action::Challenge(a, t) => format!("CHALLENGE {} -> {}", nm(g, *a), nm(g, *t)),
        Action::Boost(u) => format!("BOOST {}", nm(g, *u)),
        Action::Ability(u, n, _) => format!("ABILITY {} {n}", nm(g, *u)),
        Action::GenAbility(u, i) => format!("GENABILITY {} #{i}", nm(g, *u)),
        Action::Move(u, l) => format!("MOVE {} to {}", nm(g, *u), nm(g, *l)),
        Action::End => "END".into(),
    }
}

struct Logged {
    pol: Box<dyn Policy>,
    out: std::rc::Rc<std::cell::RefCell<Vec<String>>>,
    seat: u8,
}

impl Policy for Logged {
    fn typed_decisions(&self) -> bool {
        self.pol.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.pol.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.pol.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.pol.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        let back = self.pol.mulligan(g, p, hand);
        if p == self.seat {
            let h: Vec<String> = hand.iter().map(|u| nm(g, *u)).collect();
            let b: Vec<String> = back.iter().map(|u| nm(g, *u)).collect();
            self.out.borrow_mut().push(format!("MULL hand [{}] back [{}]", h.join(", "), b.join(", ")));
        }
        back
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let i = self.pol.choose_action(g, p, actions);
        if p == self.seat {
            let pl = g.pl(p);
            let o = g.pl(1 - p);
            let ready = pl.inkwell.iter().filter(|u| !g.c(**u).exerted).count();
            let hand: Vec<String> = pl.hand.iter().map(|u| nm(g, *u)).collect();
            let mine: Vec<String> = g.chars(p).iter().map(|u| nm(g, *u)).collect();
            let theirs: Vec<String> = g.chars(1 - p).iter().map(|u| nm(g, *u)).collect();
            let opts: Vec<String> = actions.iter().filter(|a| !matches!(a, Action::Ink(_))).map(|a| act(g, a)).collect();
            self.out.borrow_mut().push(format!(
                "T{} lore {}-{} ink {}/{} disc {} | hand [{}] | mine [{}] | theirs [{}]\n    -> {}   (other: {})",
                g.turn, pl.lore, o.lore, ready, pl.inkwell.len(), pl.discard.len(), hand.join(", "), mine.join(", "),
                theirs.join(", "), act(g, &actions[i]), opts.join("; ")
            ));
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let x = self.pol.choose(g, p, kind, options, info);
        if p == self.seat {
            let opts: Vec<String> = options.iter().map(|o| o.py()).collect();
            let pick = x.map(|i| options[i].py()).unwrap_or("None".into());
            self.out.borrow_mut().push(format!("    ask {kind} [{}] -> {pick}", opts.join(",")));
        }
        x
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let a = deck(&args[3]).expect("unknown deck");
    let b = deck(&args[4]).expect("unknown deck");
    let seed0: u64 = args[5].parse().unwrap();
    let n: u64 = args[6].parse().unwrap();
    let stdout = std::io::stdout();
    for s in seed0..seed0 + n {
        let buf = std::rc::Rc::new(std::cell::RefCell::new(Vec::new()));
        let pols: [Box<dyn Policy>; 2] = [
            Box::new(Logged { pol: roster::build(&args[1], s * 1000 + 1).unwrap(), out: buf.clone(), seat: 0 }),
            Box::new(Logged { pol: roster::build(&args[2], s * 1000 + 2).unwrap(), out: buf.clone(), seat: 9 }),
        ];
        let mut g = Game::new([&a, &b], pols, s, Some((s % 2) as u8));
        let w = g.play_game();
        let mut out = format!("===== GAME {s} (P0 {} on {}, first P{})\n", args[1], args[3], s % 2);
        for line in buf.borrow().iter() {
            out += line;
            out.push('\n');
        }
        out += &format!("RESULT winner {:?} turn {} lore {}-{}\n", w, g.turn, g.pl(0).lore, g.pl(1).lore);
        let mut lock = stdout.lock();
        lock.write_all(out.as_bytes()).unwrap();
        lock.flush().unwrap();
    }
}
