//! Self-play games with a searching bot, recording every decision its search made as a training position for
//! the no-search bots (learn::distill). No replays needed.
//!
//!     distill_data --out data/distill [--teacher mooo+search] [--opp self,cody,matt,mooo] [--games 1000]
//!                  [--seed 100000] [--threads N] [--secs 3600] [--per-shard 40]
//!
//! Game i plays deck pairing i (the bot league's 8 decks: every pair and every mirror, in turn) against
//! opponent i % len(opp); "self" is the teacher in both seats (both seats are recorded). Seats and who goes
//! first alternate. Each worker writes a shard of positions (learn::data format) plus its offsets file every
//! --per-shard games; --secs stops starting new games after that many seconds.

use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use std::time::Instant;

use lorcana::bot::human::HumanPolicy;
use lorcana::bot::roster;
use lorcana::bot::search::SearchPolicy;
use lorcana::cards::deck;
use lorcana::learn::data::{write_shard, RawPos};
use lorcana::learn::distill::{to_raw, write_offsets, Rec, F_CHANGED};
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::{Action, Game, Uid};

const DECKS: [&str; 8] = [
    "porfiry",
    "porfiry-v1",
    "amber-steel-worlds",
    "circle-of-life-worlds",
    "detectives-worlds",
    "princess-aggro-worlds",
    "emerald-ruby-worlds",
    "emerald-amethyst-red",
];

fn arg<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(|s| s.as_str())
}

/// The searcher, handing its records out after every move (the game owns the box).
struct Recorder(Arc<Mutex<Vec<Rec>>>, SearchPolicy);
impl Policy for Recorder {
    fn typed_decisions(&self) -> bool {
        self.1.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.1.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.1.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.1.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.1.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        let i = self.1.choose_action(g, p, actions);
        if let Some(r) = self.1.rec.as_mut() {
            if !r.is_empty() {
                self.0.lock().unwrap().append(r);
            }
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        self.1.choose(g, p, kind, options, info)
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let out = PathBuf::from(arg(&args, "--out").unwrap_or("data/distill"));
    let teacher = arg(&args, "--teacher").unwrap_or("mooo+search").to_string();
    let opps: Vec<String> = arg(&args, "--opp").unwrap_or("self,cody,matt,mooo").split(',').map(String::from).collect();
    let games: u64 = arg(&args, "--games").map_or(1000, |x| x.parse().unwrap());
    let seed0: u64 = arg(&args, "--seed").map_or(100_000, |x| x.parse().unwrap());
    let secs: f64 = arg(&args, "--secs").map_or(f64::INFINITY, |x| x.parse().unwrap());
    let per_shard: usize = arg(&args, "--per-shard").map_or(40, |x| x.parse().unwrap());
    let threads: usize = arg(&args, "--threads")
        .map(|x| x.parse().unwrap())
        .unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()));
    let spec = roster::resolve(&teacher).unwrap_or_else(|e| panic!("{e}"));
    let scfg = spec.search.clone().unwrap_or_else(|| panic!("{teacher} does not search"));
    std::fs::create_dir_all(&out).unwrap();
    let mut pairs: Vec<(&str, &str)> = vec![];
    for i in 0..DECKS.len() {
        for j in i + 1..DECKS.len() {
            pairs.push((DECKS[i], DECKS[j]));
        }
    }
    for d in DECKS {
        pairs.push((d, d));
    }
    let next = Arc::new(Mutex::new(0u64));
    // positions, overruled, games, teacher wins, teacher games vs others
    let tally = Arc::new(Mutex::new([0u64; 5]));
    let t0 = Instant::now();
    let workers: Vec<_> = (0..threads)
        .map(|w| {
            let (next, tally, pairs, spec, scfg, opps, out) =
                (next.clone(), tally.clone(), pairs.clone(), spec.clone(), scfg.clone(), opps.clone(), out.clone());
            let teacher = teacher.clone();
            std::thread::spawn(move || {
                let mut buf: Vec<(RawPos, Vec<f32>)> = vec![];
                let mut ngames = 0usize;
                let mut shard = 0usize;
                let flush = |buf: &mut Vec<(RawPos, Vec<f32>)>, shard: &mut usize| {
                    if buf.is_empty() {
                        return;
                    }
                    let path = out.join(format!("d{seed0}_w{w:02}_{:04}.bin.gz", *shard));
                    let (pos, offs): (Vec<RawPos>, Vec<Vec<f32>>) = std::mem::take(buf).into_iter().unzip();
                    write_shard(&path, &pos);
                    write_offsets(&path, &offs);
                    *shard += 1;
                };
                loop {
                    if t0.elapsed().as_secs_f64() > secs {
                        break;
                    }
                    let i = {
                        let mut n = next.lock().unwrap();
                        *n += 1;
                        *n - 1
                    };
                    if i >= games {
                        break;
                    }
                    let s = seed0 + i;
                    let opp = &opps[i as usize % opps.len()];
                    let (da, db) = pairs[(i / opps.len() as u64) as usize % pairs.len()];
                    let (me_seat, first) = (((i / 2) % 2) as u8, (i % 2) as u8);
                    let recs: [Arc<Mutex<Vec<Rec>>>; 2] = [Default::default(), Default::default()];
                    let mk = |seat: u8| -> Box<dyn Policy> {
                        let seed = s * 13 + 1 + seat as u64;
                        let mut sp = SearchPolicy::wrap(Box::new(HumanPolicy::new(spec.cfg.clone(), seed)), scfg.clone(), seed);
                        sp.rec = Some(vec![]);
                        Box::new(Recorder(recs[seat as usize].clone(), sp))
                    };
                    let selfplay = opp == "self";
                    let p_me = mk(me_seat);
                    let p_them = if selfplay { mk(1 - me_seat) } else { roster::build(opp, s * 13 + 2 - me_seat as u64).unwrap() };
                    let pols = if me_seat == 0 { [p_me, p_them] } else { [p_them, p_me] };
                    let (d0, d1) = (deck(da).unwrap(), deck(db).unwrap());
                    let mut g = Game::new([&d0, &d1], pols, s, Some(first));
                    let winner = g.play_game();
                    let key = format!("distill:{teacher}:{s}");
                    let mut t = [0u64; 5];
                    for seat in 0..2u8 {
                        let r = std::mem::take(&mut *recs[seat as usize].lock().unwrap());
                        for (raw, off) in to_raw(&key, seat, r) {
                            t[0] += 1;
                            t[1] += (raw.flags & F_CHANGED != 0) as u64;
                            buf.push((raw, off));
                        }
                    }
                    t[2] = 1;
                    if !selfplay {
                        t[4] = 1;
                        t[3] = (winner == Some(me_seat)) as u64;
                    }
                    {
                        let mut ta = tally.lock().unwrap();
                        for k in 0..5 {
                            ta[k] += t[k];
                        }
                    }
                    ngames += 1;
                    if ngames % per_shard == 0 {
                        flush(&mut buf, &mut shard);
                    }
                    if w == 0 && ngames % 10 == 0 {
                        let ta = *tally.lock().unwrap();
                        eprintln!(
                            "{:.0}s: {} games, {} positions ({:.1}% overruled), teacher {}/{} vs plain bots",
                            t0.elapsed().as_secs_f64(),
                            ta[2],
                            ta[0],
                            100.0 * ta[1] as f64 / ta[0].max(1) as f64,
                            ta[3],
                            ta[4]
                        );
                    }
                }
                flush(&mut buf, &mut shard);
            })
        })
        .collect();
    for w in workers {
        w.join().unwrap();
    }
    let ta = *tally.lock().unwrap();
    println!(
        "teacher={teacher} games={} positions={} overruled={:.1}% teacher vs plain {}/{} ({:.0}s)",
        ta[2],
        ta[0],
        100.0 * ta[1] as f64 / ta[0].max(1) as f64,
        ta[3],
        ta[4],
        t0.elapsed().as_secs_f64()
    );
}
