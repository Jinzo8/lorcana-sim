//! Bot parity trace: CODY / MATT / MOOO games that log every decision (compare with parity/py_bots.py).
//! Usage: bottrace <bot-a> <bot-b> <deck-a> <deck-b> <first-seed> <n-games>
use std::io::Write;

use lorcana::bot::human::{bot_config, HumanPolicy};
use lorcana::cards::deck;
use lorcana::game::Action;
use lorcana::policy::{AskInfo, Choice, Policy, TraceBuf};
use lorcana::{trace, Game, Uid};

struct Logged {
    pol: HumanPolicy,
    out: TraceBuf,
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
        self.out.borrow_mut().push(format!("mulligan P{p} {}", trace::join(&back)));
        back
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let i = self.pol.choose_action(g, p, actions);
        let acts: Vec<String> = actions.iter().map(|a| a.fmt()).collect();
        let mut t = self.out.borrow_mut();
        t.push(trace::dump(g));
        t.push(format!("  acts [{}] -> {}", acts.join("; "), actions[i].fmt()));
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let x = self.pol.choose(g, p, kind, options, info);
        let opts: Vec<String> = options.iter().map(|o| o.py()).collect();
        let pick = x.map(|i| options[i].py()).unwrap_or("None".into());
        self.out.borrow_mut().push(format!("  ask P{p} {kind} [{}] -> {pick}", opts.join(",")));
        x
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    // "<bot>+cfg:key=value,...": a bot_config bot with BotConfig fields set by name (e.g. "mooo-v4+cfg:er_line=0",
    // the Python bots exactly: Python has no Emerald/Ruby combo line)
    let cfg = |n: &str| {
        if let Some((base, opts)) = n.split_once("+cfg:") {
            let mut c = bot_config(base).expect("unknown bot");
            for kv in opts.split(',') {
                let (k, v) = kv.split_once('=').expect("+cfg: key=value");
                c.set(k, v).unwrap();
            }
            return c;
        }
        lorcana::bot::roster::spec(n).map(|s| s.cfg).or_else(|| bot_config(n)).expect("unknown bot")
    };
    let (ba, bb) = (cfg(&args[1]), cfg(&args[2]));
    let a = deck(&args[3]).expect("unknown deck");
    let b = deck(&args[4]).expect("unknown deck");
    let seed0: u64 = args[5].parse().unwrap();
    let n: u64 = args[6].parse().unwrap();
    let stdout = std::io::stdout();
    for s in seed0..seed0 + n {
        let buf: TraceBuf = std::rc::Rc::new(std::cell::RefCell::new(Vec::new()));
        let pols: [Box<dyn Policy>; 2] = [
            Box::new(Logged { pol: HumanPolicy::new(ba.clone(), s * 1000 + 1), out: buf.clone() }),
            Box::new(Logged { pol: HumanPolicy::new(bb.clone(), s * 1000 + 2), out: buf.clone() }),
        ];
        let mut g = Game::new([&a, &b], pols, s, Some((s % 2) as u8));
        let w = g.play_game();
        let mut out = format!("GAME {s}\n");
        for line in buf.borrow().iter() {
            out += line;
            out.push('\n');
        }
        out += &format!("{}\nRESULT {} T{}\n", trace::dump(&g), w.map(|x| x.to_string()).unwrap_or("None".into()), g.turn);
        let mut lock = stdout.lock();
        lock.write_all(out.as_bytes()).unwrap();
        lock.flush().unwrap();
    }
}
