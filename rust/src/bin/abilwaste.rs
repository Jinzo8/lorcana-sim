//! How often a bot ends its turn with an activated ability it could still use, per card (results/spectate-2026-12-10/abilities.md)
//! Usage: abilwaste <bot> <n games per deck pair> [decks,comma]
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::game::Action;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Game, Uid};
use std::cell::RefCell;
use std::collections::BTreeMap;
use std::rc::Rc;

type Log = Rc<RefCell<BTreeMap<String, [u64; 2]>>>;
struct Watch { inner: Box<dyn Policy>, log: Log }
impl Policy for Watch {
    fn mulligan(&mut self, g: &Game, p: u8, h: &[Uid]) -> Vec<Uid> { self.inner.mulligan(g, p, h) }
    fn choose_action(&mut self, g: &Game, p: u8, acts: &[Action]) -> usize {
        let i = self.inner.choose_action(g, p, acts);
        let mut log = self.log.borrow_mut();
        let name = |u: &Uid| format!("{} - {}", g.c(*u).d.name, g.c(*u).d.version);
        match &acts[i] {
            Action::Ability(u, ..) | Action::GenAbility(u, ..) => log.entry(name(u)).or_insert([0, 0])[0] += 1,
            Action::End => {
                let mut seen = vec![];
                for a in acts {
                    if let Action::Ability(u, ..) | Action::GenAbility(u, ..) = a {
                        if !seen.contains(u) {
                            seen.push(*u);
                            let mut k = name(u);
                            if g.c(*u).d.id == "14-133" { k += if g.pl(p).discard.len() >= 10 { " [discard 10+]" } else { " [discard <10]" }; }
                            log.entry(k).or_insert([0, 0])[1] += 1;
                        }
                    }
                }
            }
            _ => {}
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, k: &'static str, o: &[Choice], info: &AskInfo) -> Option<usize> { self.inner.choose(g, p, k, o, info) }
    fn decide(&mut self, g: &Game, p: u8, k: &'static str, d: bool, u: Option<Uid>) -> bool { self.inner.decide(g, p, k, d, u) }
    fn prefer(&mut self, g: &Game, p: u8, k: &'static str, o: &[Uid], d: Uid) -> Uid { self.inner.prefer(g, p, k, o, d) }
    fn typed_decisions(&self) -> bool { self.inner.typed_decisions() }
    fn has_decide(&self) -> bool { self.inner.has_decide() }
    fn has_prefer(&self) -> bool { self.inner.has_prefer() }
    fn last_ask(&self) -> Option<usize> { self.inner.last_ask() }
    fn options_shrunk(&mut self, a: &[usize], l: usize) { self.inner.options_shrunk(a, l) }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let bot = &a[1];
    let n: u64 = a[2].parse().unwrap();
    let decks: Vec<String> = a.get(3).map(|s| s.split(',').map(String::from).collect())
        .unwrap_or_else(|| lorcana::cards::PROVEN_DECKS.iter().map(|s| s.to_string()).collect());
    let log: Log = Rc::new(RefCell::new(BTreeMap::new()));
    let mut seed = 1u64;
    for d0 in &decks { for d1 in &decks { for _ in 0..n {
        let p0: Box<dyn Policy> = Box::new(Watch { inner: roster::build(bot, seed).unwrap(), log: log.clone() });
        let p1: Box<dyn Policy> = Box::new(Watch { inner: roster::build(bot, seed + 7).unwrap(), log: log.clone() });
        let (a0, a1) = (deck(d0).unwrap(), deck(d1).unwrap());
        let mut g = Game::new([&a0, &a1], [p0, p1], seed, None);
        g.play_game();
        seed += 1;
    }}}
    let mut v: Vec<_> = log.borrow().iter().map(|(k, x)| (k.clone(), *x)).collect();
    v.sort_by_key(|x| std::cmp::Reverse(x.1[1]));
    println!("card: used / turns ended with it still usable");
    for (k, x) in v.iter().take(30) { println!("{:6} {:6}  {}", x[0], x[1], k); }
}
