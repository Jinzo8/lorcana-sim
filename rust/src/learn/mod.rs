//! Learned models trained on duels.ink replays, natively in Rust.
//!
//! - `policy`: the v5 human move model (which legal move would a real player pick here?): the shared feature
//!   encoding, the network and its inference. Used by the `-v5` bot variants and to order moves for the search.
//! - `train`: its trainer (plain f32, hand-written backprop and Adam, multi-threaded), used by `bin/policy_train`.
//! - `data`: the training-position extractor (replay -> positions with the human's move), used by
//!   `bin/policy_data`, and the binary shard format both binaries share.
pub mod data;
pub mod distill;
pub mod policy;
pub mod train;
