//! Readable game logs: bot-vs-bot games with card names, for reading how a bot pilots a deck.
//! Usage: gamelog <bot-a> <bot-b> <deck-a> <deck-b> <first-seed> <n-games>
//! Bots are roster names (bot/roster.rs), so "mooo+search" works. Seat 0 plays deck-a; seed parity picks who starts.
use std::cell::RefCell;
use std::rc::Rc;

use lorcana::abilities as ab;
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Action, Game, Uid};

type Buf = Rc<RefCell<Vec<String>>>;

fn nm(g: &Game, u: Uid) -> String {
    let d = g.c(u).d;
    if d.version.is_empty() {
        d.name.to_string()
    } else {
        format!("{} ({})", d.name, d.version.split(' ').next().unwrap_or(""))
    }
}

fn ch(g: &Game, u: Uid) -> String {
    let c = g.c(u);
    if !c.d.is_char() {
        return format!("[{}]", nm(g, u));
    }
    format!(
        "{} {}/{}{} L{}{}{}",
        nm(g, u),
        ab::strength(g, u, false),
        ab::willpower(g, u) - c.damage,
        if c.damage > 0 { format!("(-{})", c.damage) } else { String::new() },
        ab::lore_value(g, u),
        if c.exerted { " x" } else { "" },
        if g.is_dry(u) { "" } else { " wet" }
    )
}

fn act(g: &Game, a: &Action) -> String {
    match a {
        Action::Ink(u) => format!("ink {}", nm(g, *u)),
        Action::Play(u) => format!("PLAY {} ({})", nm(g, *u), g.c(*u).d.cost),
        Action::Shift(u, t, _) => format!("SHIFT {} onto {}", nm(g, *u), nm(g, *t)),
        Action::Sing(u, s) => format!("SING {} with {}", nm(g, *u), s.iter().map(|&x| nm(g, x)).collect::<Vec<_>>().join("+")),
        Action::Quest(u) => format!("quest {} (+{})", nm(g, *u), ab::lore_value(g, *u)),
        Action::Challenge(a, t) => format!("CHALLENGE {} -> {}", ch(g, *a), ch(g, *t)),
        Action::End => "end".into(),
        o => format!("{} {}", o.kind(), o.fmt()),
    }
}

struct Logged {
    pol: Box<dyn Policy>,
    out: Buf,
    last_turn: i32,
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
        self.out.borrow_mut().push(format!(
            "P{p} mulligan back: {} | keeps: {}",
            back.iter().map(|&u| nm(g, u)).collect::<Vec<_>>().join(", "),
            hand.iter().filter(|u| !back.contains(u)).map(|&u| nm(g, u)).collect::<Vec<_>>().join(", ")
        ));
        back
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        if g.turn != self.last_turn {
            self.last_turn = g.turn;
            let o = 1 - p;
            let mut t = self.out.borrow_mut();
            t.push(format!(
                "\n== T{} P{p} | lore {}-{} | ink {} vs {} | hand {} vs {} | deck {}",
                g.turn,
                g.pl(p).lore,
                g.pl(o).lore,
                g.pl(p).inkwell.len(),
                g.pl(o).inkwell.len(),
                g.pl(p).hand.len(),
                g.pl(o).hand.len(),
                g.pl(p).deck.len()
            ));
            t.push(format!("   hand: {}", g.pl(p).hand.iter().map(|&u| format!("{}({})", nm(g, u), g.c(u).d.cost)).collect::<Vec<_>>().join(", ")));
            t.push(format!("   mine: {}", g.pl(p).play.iter().map(|&u| ch(g, u)).collect::<Vec<_>>().join(" | ")));
            t.push(format!("   opp : {}", g.pl(o).play.iter().map(|&u| ch(g, u)).collect::<Vec<_>>().join(" | ")));
        }
        let i = self.pol.choose_action(g, p, actions);
        self.out.borrow_mut().push(format!("   P{p} {}   [{} options, ink left {}]", act(g, &actions[i]), actions.len(), g.ink_available(p)));
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let x = self.pol.choose(g, p, kind, options, info);
        let show = |c: &Choice| match c {
            Choice::Card(u) => nm(g, *u),
            o => o.py(),
        };
        let pick = x.map(|i| show(&options[i])).unwrap_or("none".into());
        if options.len() > 1 || x.is_none() {
            self.out.borrow_mut().push(format!("      P{p} {kind}: {pick}  (of {})", options.iter().map(show).collect::<Vec<_>>().join(", ")));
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
    for s in seed0..seed0 + n {
        let buf: Buf = Rc::new(RefCell::new(Vec::new()));
        let pols: [Box<dyn Policy>; 2] = [
            Box::new(Logged { pol: roster::build(&args[1], s * 1000 + 1).unwrap(), out: buf.clone(), last_turn: -1 }),
            Box::new(Logged { pol: roster::build(&args[2], s * 1000 + 2).unwrap(), out: buf.clone(), last_turn: -1 }),
        ];
        let mut g = Game::new([&a, &b], pols, s, Some((s % 2) as u8));
        let w = g.play_game();
        println!("######## GAME {s}: P0 {} ({}) vs P1 {} ({})", args[3], args[1], args[4], args[2]);
        for line in buf.borrow().iter() {
            println!("{line}");
        }
        println!("RESULT winner {:?} turn {} lore {}-{}\n", w, g.turn, g.players[0].lore, g.players[1].lore);
    }
}
