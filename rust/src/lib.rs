//! Rust port of the lorcana-sim rules engine (lorcana/engine.py + lorcana/abilities.py).
//!
//! Layout (mirrors the Python package so ports stay reviewable side by side):
//! - `rng`       CPython-compatible Mersenne Twister, so seeds reproduce Python games exactly
//! - `cards`     card definitions (`cards_gen.rs` is generated from lorcana/cards.py)
//! - `game`      the rules engine: state, zone moves, legal actions, turn flow (engine.py)
//! - `abilities` hand-written card abilities and keyword logic (abilities.py)
//! - `policy`    the `Policy` trait the engine asks for decisions, plus simple policies
//! - `trace`     the text trace the parity harness compares against Python (parity/py_trace.py)
pub mod abilities;
pub mod cards;
pub mod cards_gen;
pub mod game;
pub mod policy;
pub mod rng;
pub mod trace;

pub use game::{Action, Game, GameOver, Uid};
