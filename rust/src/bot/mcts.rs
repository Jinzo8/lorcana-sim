//! Monte Carlo tree search for the look-ahead layer (bot/search.rs, `algo: "mcts"`).
//!
//! The flat search plays every root candidate out with a fixed policy and compares the averages. This one grows a
//! tree over both players' moves, several turns deep, AlphaZero style (PUCT):
//!   * the root's moves are the wrapped bot's top `cands` (after its inking, the rules-only filters and the hard
//!     rules, exactly as the flat search); by default (`root: "halving"`) the root shares out the walks by
//!     sequential halving with common deals, as the flat search does, and picks the best mean plus the `prior`
//!     bonus; with `root: "puct"` it is a PUCT node like the others and plays the most visited move;
//!   * below the root, each node's moves are the top `tree_cands` of the rollout bot's instincts (log P of the
//!     human move model + its added terms) for whoever is to move;
//!   * the priors are those instinct logits through a softmax at temperature `ptemp`;
//!   * a walk starts from a fresh redeal of what we can't see (`SearchPolicy::guess`, the hand guesser hook), so
//!     the tree is a single-observer information-set tree: a move is keyed by what it does (cards in a hand or deck
//!     by their name, cards on the table by their uid), and at each node only the moves legal in this walk's deal
//!     compete; PUCT's exploration term uses the visits of those moves only;
//!   * moves with no real choice (one legal move, inking as the bot inks, a hard rule) are played without a node;
//!   * a new leaf is judged by `leaf` (the value model by default) from the searching player's view, after the
//!     rollout bot finishes the turn (`leaf_finish`) and plays `leaf_turns` more turns; the tree stops `depth`
//!     turns after ours, as the flat search's rollouts do;
//!   * with `margin`, the bot's own move stays unless the chosen move beats it by that much.

use super::hardrules;
use super::human::{bot_config, HumanPolicy};
use super::sanity;
use super::search::{leaf_value, mix, SearchPolicy};
use crate::game::{Action, Game};
use crate::rng::PyRandom;
use crate::state::{Res, Uid, Zone};

/// A move as the tree knows it, the same in every deal.
type Key = u64;

fn key(g: &Game, a: &Action) -> Key {
    use std::hash::{Hash, Hasher};
    let id = |u: Uid| -> u32 {
        let c = g.c(u);
        if matches!(c.zone, Zone::Hand | Zone::Deck) {
            0x10000 + c.d.idx as u32 + ((c.owner as u32) << 20)
        } else {
            u as u32
        }
    };
    let mut h = std::collections::hash_map::DefaultHasher::new();
    std::mem::discriminant(a).hash(&mut h);
    match a {
        Action::Ink(u) | Action::Play(u) | Action::Quest(u) | Action::Boost(u) => id(*u).hash(&mut h),
        Action::Shift(u, t, t2) => {
            id(*u).hash(&mut h);
            id(*t).hash(&mut h);
            t2.map(id).hash(&mut h);
        }
        Action::Sing(u, s) => {
            id(*u).hash(&mut h);
            let mut v: Vec<u32> = s.iter().map(|&x| id(x)).collect();
            v.sort_unstable();
            v.hash(&mut h);
        }
        Action::Challenge(u, t) | Action::Move(u, t) => {
            id(*u).hash(&mut h);
            id(*t).hash(&mut h);
        }
        Action::Ability(u, n, t) => {
            id(*u).hash(&mut h);
            n.hash(&mut h);
            t.map(id).hash(&mut h);
        }
        Action::GenAbility(u, i) => {
            id(*u).hash(&mut h);
            i.hash(&mut h);
        }
        Action::End => {}
    }
    h.finish()
}

struct Edge {
    key: Key,
    prior: f64,
    n: u32,
    /// summed value from the view of the node's player
    w: f64,
    child: Option<u32>,
}

struct Node {
    /// the player to move
    q: u8,
    n: u32,
    w: f64,
    edges: Vec<Edge>,
    /// every move key ever ranked here (kept or not), so the instincts run again only for a new move
    seen: Vec<Key>,
}

/// Where a walk stands after the moves with no real choice.
enum Spot {
    /// a real choice for h.active among these moves
    Choice(Vec<Action>),
    /// the game ended or the tree's horizon passed
    Leaf,
}

struct Walk<'a> {
    sp: &'a SearchPolicy,
    p: u8,
    /// the last turn the tree looks into
    last_turn: i32,
    /// that turn has ended (the walk stands between turns at the horizon)
    between: bool,
    /// the instincts of each side (prior and inking), with their own turn context
    pri: [HumanPolicy; 2],
}

impl Walk<'_> {
    fn apply(&mut self, h: &mut Game, a: &Action) -> Res {
        let q = h.active;
        self.pri[q as usize].note_move(h, a);
        if *a == Action::End {
            h.end_turn()?;
            if h.ended || h.turn >= self.last_turn {
                self.between = true;
                return Ok(());
            }
            h.begin_turn()
        } else {
            h.do_action(a)
        }
    }

    /// Play the moves with no real choice, as the bots would.
    fn settle(&mut self, h: &mut Game) -> Res<Spot> {
        loop {
            if h.ended || self.between {
                return Ok(Spot::Leaf);
            }
            let q = h.active;
            let mut acts = h.legal_actions();
            let inks: Vec<Action> = acts.iter().filter(|a| matches!(a, Action::Ink(_))).cloned().collect();
            if !inks.is_empty() {
                match self.pri[q as usize].ink_step(h, q, inks, &acts) {
                    Ok(a) => {
                        self.apply(h, &a)?;
                        continue;
                    }
                    Err(rest) => acts = rest,
                }
            }
            if acts.len() > 1 {
                acts = sanity::prune(h, q, &acts, true);
            }
            if acts.len() == 1 {
                let a = acts.pop().unwrap();
                self.apply(h, &a)?;
                continue;
            }
            if let Some(a) = hardrules::hard_rule(h, q, &acts) {
                self.apply(h, &a)?;
                continue;
            }
            return Ok(Spot::Choice(acts));
        }
    }

    /// Judge a new leaf for p: the rollout bots finish the turn (`leaf_finish`) and play `leaf_turns` more, then
    /// `leaf` scores it.
    fn judge(&self, h: &mut Game) -> f64 {
        let cfg = &self.sp.cfg;
        let _ = (|| -> Res {
            if h.ended {
                return Ok(());
            }
            if !self.between {
                if !cfg.leaf_finish {
                    return Ok(());
                }
                loop {
                    let acts = h.legal_actions();
                    let q = h.active;
                    let mut pol = h.policies[q as usize].take().unwrap();
                    let i = pol.choose_action(h, q, &acts);
                    h.policies[q as usize] = Some(pol);
                    if acts[i] == Action::End {
                        break;
                    }
                    h.do_action(&acts[i])?;
                }
                h.end_turn()?;
            }
            for _ in 0..cfg.leaf_turns {
                if h.ended {
                    break;
                }
                h.take_turn()?;
            }
            Ok(())
        })();
        leaf_value(h, self.p, cfg)
    }
}

impl SearchPolicy {
    /// The tree search over the root candidates `order` (indexes into `acts`, best instinct first), `lp` the
    /// wrapped bot's move scores on `seen`. Returns the index of the move to play.
    pub(crate) fn mcts(&mut self, g: &Game, seen: &Game, p: u8, acts: &[Action], lp: &[f64], order: &[usize]) -> usize {
        self.stats.searched += 1;
        self.n += 1;
        let cfg = self.cfg.clone();
        let dseed = mix(self.seed ^ mix(self.n ^ ((g.turn as u64) << 32) ^ 0x3C75));
        let top = order[0];
        let lists = if cfg.infer { super::search::fitting_lists(g, p) } else { vec![] };
        // root: the wrapped bot's own candidates and priors
        let lmax = lp[top];
        let z: Vec<f64> = order.iter().map(|&i| ((lp[i] - lmax) / cfg.ptemp).exp()).collect();
        let zs: f64 = z.iter().sum();
        let mut nodes: Vec<Node> = vec![Node {
            q: p,
            n: 0,
            w: 0.0,
            edges: order.iter().zip(&z).map(|(&i, &x)| Edge { key: i as Key, prior: x / zs, n: 0, w: 0.0, child: None }).collect(),
            seen: vec![],
        }];
        let mut tree_cfg = super::roster::spec(&cfg.roll).map(|x| x.cfg).or_else(|| bot_config(&cfg.roll)).expect("unknown rollout bot");
        if let Some(x) = cfg.tree_gain.or(cfg.roll_gain) {
            tree_cfg.gain = x;
        }
        let last_turn = g.turn + cfg.depth.min(400) as i32;
        let sp: &SearchPolicy = self;
        // one walk from a fresh deal (seed s); `force` makes it start with that root edge
        let walk = |nodes: &mut Vec<Node>, s: u64, force: Option<usize>| {
            let mut h = g.clone_with(sp.roll_pols(s));
            let mut rng = PyRandom::new(mix(s) >> 11);
            if cfg.infer {
                super::search::infer_hidden(&mut h, p, &mut rng, &lists);
            }
            sp.guess.redeal(&mut h, p, &mut rng);
            h.rng = PyRandom::new(mix(s ^ 0xABCD) >> 11);
            let mk = |k: u64| {
                let mut x = HumanPolicy::new(tree_cfg.clone(), mix(s ^ k ^ 0x77) >> 11);
                x.gr.simulating = true;
                x
            };
            let mut w = Walk { sp, p, last_turn, between: false, pri: [mk(1), mk(2)] };
            *w.pri[p as usize].ctx.borrow_mut() = sp.ctx.clone();
            let mut path: Vec<(usize, usize)> = vec![];
            let mut cur = 0usize;
            let mut acts_here: Vec<Action> = acts.to_vec();
            let v = loop {
                // the moves legal here, matched to the node's edges (the root's edges are indexes into acts)
                let avail: Vec<(usize, Action)> = if cur == 0 {
                    (0..nodes[0].edges.len()).map(|e| (e, acts[nodes[0].edges[e].key as usize].clone())).collect()
                } else {
                    let node = &mut nodes[cur];
                    let keys: Vec<Key> = acts_here.iter().map(|a| key(&h, a)).collect();
                    if keys.iter().any(|k| !node.seen.contains(k)) {
                        // a move this node hasn't ranked: rank this deal's moves, add the new top ones
                        let q = node.q;
                        let (sc, _) = w.pri[q as usize].instinct(&h, q, &acts_here);
                        let mut ord: Vec<usize> = (0..acts_here.len()).collect();
                        ord.sort_by(|&i, &j| sc[j].partial_cmp(&sc[i]).unwrap().then(i.cmp(&j)));
                        ord.truncate(cfg.tree_cands.max(1));
                        let m = sc[ord[0]];
                        let zz: Vec<f64> = ord.iter().map(|&i| ((sc[i] - m) / cfg.ptemp).exp()).collect();
                        let zsum: f64 = zz.iter().sum();
                        for (&i, &x) in ord.iter().zip(&zz) {
                            if !node.edges.iter().any(|e| e.key == keys[i]) {
                                node.edges.push(Edge { key: keys[i], prior: x / zsum, n: 0, w: 0.0, child: None });
                            }
                        }
                        for k in &keys {
                            if !node.seen.contains(k) {
                                node.seen.push(*k);
                            }
                        }
                    }
                    let mut out = vec![];
                    for (e, ed) in node.edges.iter().enumerate() {
                        if let Some(i) = keys.iter().position(|k| *k == ed.key) {
                            out.push((e, acts_here[i].clone()));
                        }
                    }
                    out
                };
                if avail.is_empty() {
                    break w.judge(&mut h);
                }
                // PUCT over the available moves
                let node = &nodes[cur];
                let ptot: f64 = avail.iter().map(|&(e, _)| node.edges[e].prior).sum::<f64>().max(1e-12);
                let ntot: u32 = avail.iter().map(|&(e, _)| node.edges[e].n).sum();
                let parent_q = if node.n > 0 { node.w / node.n as f64 } else { 0.5 };
                let sq = (ntot as f64 + 1.0).sqrt();
                let mut best = (f64::NEG_INFINITY, 0usize);
                for (k, &(e, _)) in avail.iter().enumerate() {
                    if cur == 0 && force.is_some() {
                        if Some(e) == force {
                            best = (0.0, k);
                        }
                        continue;
                    }
                    let ed = &node.edges[e];
                    let qv = if ed.n > 0 { ed.w / ed.n as f64 } else { parent_q - cfg.fpu };
                    let u = qv + cfg.cpuct * ed.prior / ptot * sq / (1.0 + ed.n as f64);
                    if u > best.0 {
                        best = (u, k);
                    }
                }
                let (e, a) = avail[best.1].clone();
                path.push((cur, e));
                let child = nodes[cur].edges[e].child;
                if w.apply(&mut h, &a).is_err() {
                    break leaf_value(&h, p, &cfg);
                }
                let spot = w.settle(&mut h);
                match (spot, child) {
                    (Ok(Spot::Choice(next)), Some(c)) if nodes[c as usize].q == h.active => {
                        cur = c as usize;
                        acts_here = next;
                    }
                    (Ok(Spot::Choice(_)), None) => {
                        let c = nodes.len() as u32;
                        nodes.push(Node { q: h.active, n: 0, w: 0.0, edges: vec![], seen: vec![] });
                        nodes[cur].edges[e].child = Some(c);
                        break w.judge(&mut h);
                    }
                    _ => break w.judge(&mut h),
                }
            };
            for &(nd, e) in &path {
                let vq = if nodes[nd].q == p { v } else { 1.0 - v };
                nodes[nd].n += 1;
                nodes[nd].w += vq;
                let ed = &mut nodes[nd].edges[e];
                ed.n += 1;
                ed.w += vq;
            }
        };
        let n_root = nodes[0].edges.len();
        let lmax_ = lmax;
        // questing into a free kill (bot/expose.rs, `expose`): the same penalty the flat search takes off a quest
        let risk = if cfg.expose > 0.0 { super::expose::quest_risks(seen, acts) } else { vec![0.0; acts.len()] };
        let exposed = risk.iter().any(|&r| r > 0.0);
        // the bot's own preference, as the flat search adds it, less the free-kill penalty
        let bonus = |e: &Edge| cfg.prior * (lp[e.key as usize] - lmax_) - cfg.expose * risk[e.key as usize];
        let mean = |e: &Edge| if e.n > 0 { e.w / e.n as f64 } else { -1.0 };
        let mut walks = 0u64;
        let best_edge: usize = if cfg.root == "halving" {
            // the root as the flat search: sequential halving over the candidates, walk j of every candidate from
            // the same deal; below the root the walks grow the tree
            let mut alive: Vec<usize> = (0..n_root).collect();
            let rounds = (usize::BITS - (alive.len() - 1).leading_zeros()).max(1) as usize;
            let mut cnt = vec![0u64; n_root];
            for r in 0..rounds {
                let per = (cfg.iters / (alive.len() * rounds)).max(1);
                for &e in &alive {
                    for _ in 0..per {
                        cnt[e] += 1;
                        walk(&mut nodes, dseed ^ mix(cnt[e]), Some(e));
                        walks += 1;
                    }
                }
                if r + 1 < rounds {
                    let sc = |e: usize| mean(&nodes[0].edges[e]) + bonus(&nodes[0].edges[e]);
                    alive.sort_by(|&a, &b| sc(b).partial_cmp(&sc(a)).unwrap().then(a.cmp(&b)));
                    alive.truncate((alive.len() + 1) / 2);
                }
            }
            let sc = |e: usize| mean(&nodes[0].edges[e]) + bonus(&nodes[0].edges[e]);
            *alive.iter().max_by(|&&a, &&b| sc(a).partial_cmp(&sc(b)).unwrap().then(b.cmp(&a))).unwrap()
        } else {
            for it in 0..cfg.iters as u64 {
                walk(&mut nodes, dseed ^ mix(it + 1), None);
                walks += 1;
            }
            let root = &nodes[0];
            (0..n_root)
                .max_by(|&a, &b| {
                    let (x, y) = (&root.edges[a], &root.edges[b]);
                    x.n.cmp(&y.n).then(mean(x).partial_cmp(&mean(y)).unwrap()).then(b.cmp(&a))
                })
                .unwrap()
        };
        self.stats.rollouts += walks;
        if exposed {
            self.stats.exposed += 1;
        }
        let root = &nodes[0];
        let be = best_edge;
        let mut best = root.edges[be].key as usize;
        if cfg.margin > 0.0 && best != top {
            let te = root.edges.iter().find(|e| e.key as usize == top).unwrap();
            if te.n > 0 && mean(&root.edges[be]) + bonus(&root.edges[be]) - mean(te) < cfg.margin {
                best = top;
            }
        }
        if best != top {
            self.stats.changed += 1;
        }
        self.last_scores = root.edges.iter().filter(|e| e.n > 0).map(|e| (acts[e.key as usize].clone(), mean(e), e.n as usize)).collect();
        let mut q: Vec<Option<f32>> = vec![None; acts.len()];
        for e in &root.edges {
            if e.n > 0 {
                q[e.key as usize] = Some(mean(e) as f32);
            }
        }
        self.record(g, seen, p, acts, lp, best, top, q);
        best
    }
}
