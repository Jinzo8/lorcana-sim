//! The distillation records (learn::distill) hold exactly what the policy model sees: rescoring a record's stored
//! inputs with v5 (the bot here is mooo-v5) gives back the bot's model part (its scores minus the stored offsets), up to the softmax's
//! constant, so training on the records with the offsets trains the very scores the bot plays on.
use std::sync::{Arc, Mutex};

use lorcana::bot::human::{bot_config, HumanPolicy};
use lorcana::bot::search::{SearchConfig, SearchPolicy};
use lorcana::cards::deck;
use lorcana::game::{Action, Game};
use lorcana::learn::distill::Rec;
use lorcana::learn::policy::{log_softmax, policy_net, EncMove};
use lorcana::learn::train::{forward, Cache};
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::state::Uid;

struct Rc(Arc<Mutex<Vec<Rec>>>, SearchPolicy);
impl Policy for Rc {
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.1.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let i = self.1.choose_action(g, p, actions);
        self.0.lock().unwrap().append(self.1.rec.as_mut().unwrap());
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.1.choose(g, p, kind, options, info)
    }
}

#[test]
fn records_rescore_to_the_bots_model_part() {
    let cfg = SearchConfig { sims: 6, depth: 1, cands: 3, ..SearchConfig::default() };
    let recs: Arc<Mutex<Vec<Rec>>> = Default::default();
    let mut sp = SearchPolicy::wrap(Box::new(HumanPolicy::new(bot_config("mooo-v5").unwrap(), 5)), cfg, 5);
    sp.rec = Some(vec![]);
    let me: Box<dyn Policy> = Box::new(Rc(recs.clone(), sp));
    let them: Box<dyn Policy> = Box::new(HumanPolicy::new(bot_config("cody").unwrap(), 6));
    let (d0, d1) = (deck("amber-steel-worlds").unwrap(), deck("emerald-ruby-worlds").unwrap());
    let mut g = Game::new([&d0, &d1], [me, them], 3, Some(0));
    g.play_game();
    let recs = recs.lock().unwrap();
    assert!(recs.len() >= 5, "only {} searched decisions", recs.len());
    let net = policy_net();
    for r in recs.iter() {
        let dense: Vec<f32> = r.dense.iter().enumerate().map(|(i, x)| (x - net.dmean[i]) / net.dstd[i]).collect();
        let cards: Vec<(u8, u32)> = r.cards.iter().map(|&(z, c)| (z, net.idx(Some(c)))).collect();
        let (moves, phi): (Vec<EncMove>, Vec<f32>) = net.enc_moves(&r.moves);
        let z = forward(&net.params, &net.dims, &dense, &cards, &moves, &phi, &mut Cache::default());
        let lp = log_softmax(&z.iter().map(|&x| x as f64).collect::<Vec<_>>());
        let model: Vec<f64> = r.scores.iter().zip(&r.offsets).map(|(s, o)| (s - o) as f64).collect();
        let shift = model[0] - lp[0];
        for j in 0..lp.len() {
            assert!((model[j] - lp[j] - shift).abs() < 2e-3, "move {j}: model part {} vs rescored {}", model[j], lp[j] + shift);
        }
        assert!(r.chosen < r.moves.len() as u16 && r.top < r.moves.len() as u16);
    }
}
