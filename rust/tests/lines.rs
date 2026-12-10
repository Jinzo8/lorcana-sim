//! Turn lines (bot/lines.rs) and the board-control arithmetic (bot/control.rs): the planner finds a set-up move
//! and its payoff, the search plays the line, and the line's cards stay out of the inkwell.
use lorcana::bot::human::{bot_config, HumanPolicy};
use lorcana::bot::lines::{pieces, plan, Plan};
use lorcana::bot::roster::{self, resolve};
use lorcana::bot::search::SearchPolicy;
use lorcana::bot::control;
use lorcana::cards::deck;
use lorcana::policy::Policy;
use lorcana::state::Zone;
use lorcana::{Action, Game, Uid};

const MALICIOUS: &str = "Malicious, Mean, and Scary";
const WITHER: &str = "To Wither a Flower";

/// Circle of Life (seat 0, to move) against Amber/Steel, with empty hands and boards.
fn table() -> Game {
    let (a, b) = (deck("circle-of-life-worlds").unwrap(), deck("amber-steel-worlds").unwrap());
    let mut g = Game::new([&a, &b], [roster::build("mooo", 1).unwrap(), roster::build("mooo", 2).unwrap()], 5, Some(0));
    g.setup().unwrap();
    g.begin_turn().unwrap();
    g.begin_turn().unwrap();
    assert_eq!(g.active, 0);
    for p in 0..2 {
        for u in g.pl(p).hand.clone() {
            g.move_to(u, Zone::Deck).unwrap();
        }
    }
    g
}

/// A card named `name` from p's deck.
fn find(g: &Game, p: u8, name: &str) -> Uid {
    *g.pl(p).deck.iter().find(|&&u| g.c(u).d.name == name).unwrap_or_else(|| panic!("no {name} in the deck"))
}

fn put(g: &mut Game, p: u8, name: &str, zone: Zone) -> Uid {
    let u = find(g, p, name);
    g.move_to(u, zone).unwrap();
    g.cm(u).entered_turn = 0;
    g.refresh_auras();
    u
}

/// n ready ink for p, from cards that are not `keep`.
fn ink(g: &mut Game, p: u8, n: usize, keep: &[&str]) {
    for _ in 0..n {
        let u = *g.pl(p).deck.iter().find(|&&u| !keep.contains(&g.c(u).d.name)).unwrap();
        g.move_to(u, Zone::Inkwell).unwrap();
    }
}

/// Three small Amber/Steel characters that Malicious (1 damage each) then Wither (2 more) banishes, and neither
/// card banishes alone.
fn small_board(g: &mut Game) -> Vec<Uid> {
    ["Lilo", "Stitch", "Pudge"].iter().map(|n| put(g, 1, n, Zone::Play)).collect()
}

#[test]
fn control_arithmetic() {
    let mut g = table();
    let stitch = put(&mut g, 1, "Stitch", Zone::Play); // 1/3, 1 lore
    let chern = put(&mut g, 0, "Chernabog", Zone::Play); // 5/4
    let angel = put(&mut g, 0, "Angel", Zone::Play); // 2/2
    assert!(control::kills(&g, chern, stitch) && !control::kills_back(&g, chern, stitch));
    assert!(!control::kills(&g, angel, stitch));
    g.cm(stitch).damage = 1;
    assert!(control::kills(&g, angel, stitch));
    assert_eq!(control::threat_lore(&g, 1), 1);
    // a quester is worth its lore over the turns it has left, plus the card and its body
    let w = control::worth(&g, stitch);
    assert!(w > 3.0 && w < 6.0, "{w}");
    g.plm(1).lore = 19;
    assert!(control::worth(&g, stitch) < w, "one turn from winning, later lore is worth nothing");
}

#[test]
fn planner_finds_the_set_up_and_its_payoff() {
    let mut g = table();
    let theirs = small_board(&mut g);
    let (m, w) = (put(&mut g, 0, MALICIOUS, Zone::Hand), put(&mut g, 0, WITHER, Zone::Hand));
    ink(&mut g, 0, 7, &[MALICIOUS, WITHER]);
    let lines = plan(&g, 0, &Plan::default());
    assert!(!lines.is_empty(), "no line found");
    assert_eq!(lines[0].steps[..2], [Action::Play(m), Action::Play(w)]);
    let mut h = g.clone_with([roster::build("mooo", 1).unwrap(), roster::build("mooo", 2).unwrap()]);
    for a in &lines[0].steps {
        h.do_action(a).unwrap();
    }
    assert!(theirs.iter().all(|&u| h.c(u).zone != Zone::Play), "the line leaves their board standing");
}

#[test]
fn no_line_without_a_payoff() {
    // Malicious alone banishes nothing here, and with 3 ink Wither can't follow
    let mut g = table();
    small_board(&mut g);
    put(&mut g, 0, MALICIOUS, Zone::Hand);
    put(&mut g, 0, WITHER, Zone::Hand);
    ink(&mut g, 0, 3, &[MALICIOUS, WITHER]);
    assert!(plan(&g, 0, &Plan::default()).is_empty());
    // and nothing to plan against an empty board
    let mut g = table();
    put(&mut g, 0, MALICIOUS, Zone::Hand);
    put(&mut g, 0, WITHER, Zone::Hand);
    ink(&mut g, 0, 7, &[MALICIOUS, WITHER]);
    assert!(plan(&g, 0, &Plan::default()).is_empty());
}

#[test]
fn line_cards_are_held_for_the_turn_they_come_online() {
    let mut g = table();
    small_board(&mut g);
    let (m, w) = (put(&mut g, 0, MALICIOUS, Zone::Hand), put(&mut g, 0, WITHER, Zone::Hand));
    put(&mut g, 0, "Tod", Zone::Hand);
    ink(&mut g, 0, 5, &[MALICIOUS, WITHER]);
    let cfg = Plan::default();
    // 5 ink: nothing now, both cards with 2 more
    assert!(pieces(&g, 0, 0, &cfg).is_empty());
    let mut held = pieces(&g, 0, 2, &cfg);
    held.sort();
    let mut want = vec![m, w];
    want.sort();
    assert_eq!(held, want);
}

#[test]
fn search_plays_the_line_and_keeps_its_cards_out_of_the_inkwell() {
    assert!(!resolve("mooo+search").unwrap().search.unwrap().lines, "lines are opt-in");
    let cfg = resolve("mooo+search:lines=true,sims=24").unwrap().search.unwrap();
    assert!(cfg.lines);
    let mut g = table();
    let theirs = small_board(&mut g);
    // their board is ahead on lore
    g.plm(1).lore = 8;
    let (m, w) = (put(&mut g, 0, MALICIOUS, Zone::Hand), put(&mut g, 0, WITHER, Zone::Hand));
    let tod = put(&mut g, 0, "Tod", Zone::Hand);
    ink(&mut g, 0, 6, &[MALICIOUS, WITHER, "Tod"]);
    let mut sp = SearchPolicy::wrap(Box::new(HumanPolicy::new(bot_config("mooo").unwrap(), 9)), cfg, 9);
    let mut played = vec![];
    for _ in 0..8 {
        let acts = g.legal_actions();
        let a = acts[sp.choose_action(&g, 0, &acts)].clone();
        if a == Action::End {
            break;
        }
        played.push(a.clone());
        g.do_action(&a).unwrap();
    }
    assert!(!played.contains(&Action::Ink(m)) && !played.contains(&Action::Ink(w)), "a line card was inked: {played:?}");
    assert!(played.contains(&Action::Ink(tod)), "{played:?}");
    let (im, iw) = (played.iter().position(|a| *a == Action::Play(m)), played.iter().position(|a| *a == Action::Play(w)));
    assert!(im.is_some() && iw.is_some() && im < iw, "the line was not played in order: {played:?}");
    assert!(theirs.iter().all(|&u| g.c(u).zone != Zone::Play));
    assert!(sp.stats.lines_offered >= 1 && sp.stats.held >= 1, "{:?}", sp.stats);
}
