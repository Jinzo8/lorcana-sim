//! Questing into a free kill (bot/expose.rs): a quest is charged for what it exposes, only when the kill is free.
use lorcana::bot::expose::{killers, quest_risks, risk};
use lorcana::bot::roster;
use lorcana::cards::deck;
use lorcana::state::Zone;
use lorcana::{Action, Game, Uid};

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

fn to_play(g: &mut Game, u: Uid) {
    g.move_to(u, Zone::Play).unwrap();
    g.cm(u).entered_turn = 0;
    g.refresh_auras();
}

/// A plain character (no keywords, no abilities) from p's deck matching `ok`.
fn pick(g: &Game, p: u8, ok: impl Fn(&Game, Uid) -> bool) -> Option<Uid> {
    g.pl(p).deck.iter().copied().find(|&u| {
        let d = &g.c(u).d;
        d.is_char() && !d.evasive && !d.bodyguard && ok(g, u)
    })
}

#[test]
fn quest_into_a_free_kill_is_charged() {
    let mut g = table();
    let ours = pick(&g, 0, |g, u| g.c(u).d.lore >= 1 && g.c(u).d.willpower <= 3).expect("a small quester");
    to_play(&mut g, ours);
    let (w, s) = (g.c(ours).d.willpower, g.c(ours).d.strength);
    let big = pick(&g, 1, |g, u| g.c(u).d.strength >= w && g.c(u).d.willpower > s).expect("a bigger opposing character");
    to_play(&mut g, big);
    assert_eq!(killers(&g, ours), vec![big]);
    assert!(risk(&g, ours) > 0.0);
    let acts = g.legal_actions();
    let r = quest_risks(&g, &acts);
    let q = acts.iter().position(|a| *a == Action::Quest(ours)).expect("the quest is legal");
    assert!(r[q] > 0.0);
    assert!(acts.iter().zip(&r).all(|(a, &x)| matches!(a, Action::Quest(_)) || x == 0.0));
}

#[test]
fn no_charge_when_the_attacker_would_die_too() {
    let mut g = table();
    let ours = pick(&g, 0, |g, u| g.c(u).d.lore >= 1 && g.c(u).d.strength >= 2).expect("a quester that hits back");
    to_play(&mut g, ours);
    let s = g.c(ours).d.strength;
    // an opposing character that would banish ours but falls to the hit back
    let w = g.c(ours).d.willpower;
    if let Some(t) = pick(&g, 1, |g, u| g.c(u).d.strength >= w && g.c(u).d.willpower <= s) {
        to_play(&mut g, t);
        assert!(killers(&g, ours).is_empty());
        assert_eq!(risk(&g, ours), 0.0);
    }
}

#[test]
fn on_by_default_and_noexpose_turns_it_off() {
    use lorcana::bot::roster::resolve;
    for name in ["mooo+search", "cody", "matt", "zach-v1"] {
        assert_eq!(resolve(name).unwrap().search.unwrap().expose, 0.01, "{name}");
        assert_eq!(resolve(&format!("{name}-noexpose")).unwrap().search.unwrap().expose, 0.0, "{name}-noexpose");
    }
    // ZACH (since the 2026-12-11 rebrand) counts free kills at the leaves instead of the quest penalty
    let z = resolve("zach").unwrap().search.unwrap();
    assert_eq!((z.expose, z.leaf_expose), (0.0, 0.1));
    assert_eq!(resolve("mooo+search:expose=0.02").unwrap().search.unwrap().expose, 0.02);
    assert_eq!(resolve("mooo+search-nofocus-noexpose+cfg:mull_model=0").unwrap().search.unwrap().expose, 0.0);
}

#[test]
fn leaf_term_counts_free_kills_for_the_side_to_move() {
    use lorcana::bot::expose::leaf_term;
    let mut g = table();
    // seat 0 to move; an exerted opposing quester that one of ours kills and survives
    let theirs = pick(&g, 1, |g, u| g.c(u).d.lore >= 1 && g.c(u).d.willpower <= 3).expect("a small quester");
    to_play(&mut g, theirs);
    let (w, s) = (g.c(theirs).d.willpower, g.c(theirs).d.strength);
    let big = pick(&g, 0, |g, u| g.c(u).d.strength >= w && g.c(u).d.willpower > s).expect("a bigger character");
    to_play(&mut g, big);
    assert_eq!(leaf_term(&g, 0), 0.0, "a ready character can't be challenged");
    g.cm(theirs).exerted = true;
    let x = leaf_term(&g, 0);
    assert!(x > 0.0);
    assert_eq!(leaf_term(&g, 1), -x);
}
