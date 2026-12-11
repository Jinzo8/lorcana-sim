//! joblog: erlog for a `games` jobs file. Readable decision log for a roster bot (any name roster::build takes, search included) in seat 0: hand, board,
//! chosen move and the other options at every decision. Usage: erlog <bot-a> <bot-b> <deck-a> <deck-b> <first-seed> <n-games>

use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::game::Action;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Game, Uid};

fn nm(g: &Game, u: Uid) -> String {
    let d = g.c(u).d;
    format!("{}({})", d.full_name(), d.cost)
}

fn ch(g: &Game, u: Uid) -> String {
    let c = g.c(u);
    format!(
        "{} {}/{}{}{}{}",
        c.d.full_name(),
        lorcana::abilities::strength(g, u, false),
        lorcana::abilities::willpower(g, u),
        if c.damage > 0 { format!(" dmg{}", c.damage) } else { String::new() },
        if c.exerted { " x" } else { "" },
        if c.entered_turn == g.turn { " new" } else { "" }
    )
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
            let mine: Vec<String> = g.chars(p).iter().map(|u| ch(g, *u)).collect();
            let items: Vec<String> = pl.play.iter().filter(|u| !g.chars(p).contains(u)).map(|u| g.c(*u).d.full_name().to_string()).collect();
            let theirs: Vec<String> = g.chars(1 - p).iter().map(|u| ch(g, *u)).collect();
            let opts: Vec<String> = actions.iter().filter(|a| !matches!(a, Action::Ink(_))).map(|a| act(g, a)).collect();
            self.out.borrow_mut().push(format!(
                "T{} lore {}-{} ink {}/{} disc {} (+{} this turn) opp hand {} ink {} | hand [{}] | mine [{}] | items [{}] | theirs [{}]\n    -> {}   (other: {})",
                g.turn, pl.lore, o.lore, ready, pl.inkwell.len(), pl.discard.len(), pl.discarded_turn, o.hand.len(), o.inkwell.len(), hand.join(", "), mine.join(", "), items.join(", "),
                theirs.join(", "), act(g, &actions[i]), opts.join("; ")
            ));
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let x = self.pol.choose(g, p, kind, options, info);
        if p == self.seat {
            let f = |o: &Choice| match o { Choice::Card(u) => g.c(*u).d.full_name().to_string(), o => o.py() };
            let opts: Vec<String> = options.iter().map(f).collect();
            let pick = x.map(|i| f(&options[i])).unwrap_or("None".into());
            self.out.borrow_mut().push(format!("    ask {kind} [{}] -> {pick}", opts.join(",")));
        }
        x
    }
}

fn main() {
    // joblog <jobs.jsonl> <seat to log>: the `games` jobs, replayed with a readable decision log for one seat
    let args: Vec<String> = std::env::args().collect();
    let seat: u8 = args[2].parse().unwrap();
    let text = std::fs::read_to_string(&args[1]).unwrap();
    for line in text.lines().filter(|l| !l.trim().is_empty()) {
        let job: serde_json::Value = serde_json::from_str(line).unwrap();
        let buf = std::rc::Rc::new(std::cell::RefCell::new(Vec::new()));
        let mk = |i: usize| -> Box<dyn Policy> {
            Box::new(Logged {
                pol: roster::build(job["bots"][i].as_str().unwrap(), job["pol_seeds"][i].as_u64().unwrap()).unwrap(),
                out: buf.clone(),
                seat: if i as u8 == seat { seat } else { 9 },
            })
        };
        let a = deck(job["decks"][0].as_str().unwrap()).expect("unknown deck");
        let b = deck(job["decks"][1].as_str().unwrap()).expect("unknown deck");
        let pols: [Box<dyn Policy>; 2] = [mk(0), mk(1)];
        let mut g = Game::new([&a, &b], pols, job["seed"].as_u64().unwrap(), job["first"].as_u64().map(|f| f as u8));
        let w = g.play_game();
        let mut out = format!("===== GAME {} (logging P{seat} {} on {})\n", job["id"], job["bots"][seat as usize], job["decks"][seat as usize]);
        for l in buf.borrow().iter() {
            out += l;
            out.push('\n');
        }
        out += &format!("RESULT winner {:?} turn {} lore {}-{}\n", w, g.turn, g.pl(0).lore, g.pl(1).lore);
        print!("{out}");
    }
}
