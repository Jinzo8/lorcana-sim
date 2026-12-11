//! Rust port of the lorcana-sim rules engine (lorcana/engine.py, abilities.py, generic.py, custom*.py).
//!
//! Layout (mirrors the Python package so ports stay reviewable side by side):
//! - `rng`       CPython-compatible Mersenne Twister, so seeds reproduce Python games exactly
//! - `cards`     card definitions, loaded from data/cards.json (exported by tools/gen_cards.py); `ids` is generated
//! - `state`     game state types (cards in a game, players, dict-like containers)
//! - `game`      the rules engine: zone moves, legal actions, turn flow (engine.py)
//! - `abilities` hand-written card abilities and keyword logic (abilities.py)
//! - `generic`   abilities parsed from card text and the custom Core cards (generic.py, custom*.py)
//! - `policy`    the `Policy` trait the engine asks for decisions, plus simple policies
//! - `stats`     per-card ability counters for bulk runs (off unless bin/fastsim turns them on)
//! - `trace`     the text trace the parity harness compares against Python (parity/py_trace.py)
pub mod abilities;
pub mod bot;
pub mod replay;
pub mod cards;
pub mod game;
pub mod custom;
pub mod decision;
pub mod generic;
pub mod ids;
pub mod policy;
pub mod rng;
pub mod state;
pub mod stats;
pub mod trace;
pub mod val;
pub mod value;
pub mod learn;
pub mod guess;
pub mod overlay;

pub use game::{Action, Game};
pub use state::{GameOver, Res, Uid};

/// mimalloc for every binary: search copies whole games thousands of times a move, and the system allocator was
/// about a quarter of a search bot's time. (Allocation only: results are unchanged.)
#[global_allocator]
static GLOBAL: mimalloc::MiMalloc = mimalloc::MiMalloc;
