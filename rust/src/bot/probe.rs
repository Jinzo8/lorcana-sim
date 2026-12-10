//! Values the bot parity probe logs at a decision (src/bin/botprobe.rs, parity/py_botprobe.py).
use super::eval;
use crate::game::{Action, Game};

fn b(x: f64) -> String {
    format!("{:x}", x.to_bits())
}

pub fn lines(g: &Game, p: u8, _actions: &[Action]) -> Vec<String> {
    let mut out = vec![];
    out.push(format!(
        "T{} P{p} eval {} {} learned {} {} combo {} {}",
        g.turn,
        b(eval::evaluate(g, 0)),
        b(eval::evaluate(g, 1)),
        b(eval::win_logit(g, 0)),
        b(eval::win_logit(g, 1)),
        b(eval::combo_potential(g, 0)),
        b(eval::combo_potential(g, 1)),
    ));
    out
}
