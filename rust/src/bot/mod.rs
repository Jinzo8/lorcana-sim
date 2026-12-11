//! The human-style bots CODY, MATT and MOOO (lorcana/bots.py) and what they are built on: the greedy evaluation
//! and effect choices of ai.GreedyPolicy, the rules-only move filters (sanity.py) and hard rules (hardrules.py),
//! the human move model (humannet.py), the human ink and mulligan models, and HumanPolicy itself.
pub mod eval;
pub mod irtags;
pub mod probe;
pub mod greedy;
pub mod nets;
pub mod hardrules;
pub mod human;
pub mod mulligan;
pub mod mullmodel;
pub mod handink;
pub mod sanity;
pub mod fundamentals;
pub mod matchup;
pub mod roster;
pub mod search;
pub mod infofirst;
pub mod enginefirst;
pub mod plan;
pub mod turnplan;
pub mod mcts;
pub mod principles;
pub mod erline;
pub mod leviathan;
pub mod notes;
pub mod control;
pub mod expose;
pub mod focus;
pub mod lines;
pub mod race;
pub mod deep;
