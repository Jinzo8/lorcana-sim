//! duels.ink game data: replay files, the snapshot -> advisor state mapping, building sim positions from them,
//! and the per-move sim check (ports of advisor/duels.py, advisor/state.py and the replay half of
//! tools/human_games.py).

pub mod advisor;
pub mod check;
pub mod duels;
pub mod py;
pub mod registry;
