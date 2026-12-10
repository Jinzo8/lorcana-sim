//! Engine and card rulings found by the 2026-12-10 logic audit (results/engine-audit/README.md), each one checked
//! against the printed card or the official notes. The same cases run on the Python engine in
//! tests/test_engine_audit.py.
use lorcana::abilities as ab;
use lorcana::bot::sanity::{cares_about_plays, prune};
use lorcana::cards::by_id;
use lorcana::policy::{AskInfo, Choice, Policy};
use lorcana::state::Zone;
use lorcana::{Action, Game, Uid};

const DALE: &str = "12-22"; // Dale - Ready for His Shot 0/4: SPIKE SUIT
const LUISA: &str = "12-62"; // Luisa Madrigal - Pushing Through 0/3, Challenger +2
const THOMAS: &str = "11-1"; // Thomas - Wide-Eyed Recruit 0/4
const MOWGLI: &str = "10-19"; // Mowgli - Man Cub: opponent reveals their hand
const WITHER: &str = "13-101"; // To Wither a Flower
const MEILIN: &str = "13-16"; // Meilin Lee - Losing Control: text mentions "play" and "song", no play trigger
const LENNY: &str = "12-79"; // Lenny - Toy Binoculars: "whenever you play an action"
const JUDY: &str = "14-9"; // Judy Hopps - Helpful Officer: remove up to 2 damage from chosen character
const MILO: &str = "12-82"; // Milo Thatch - Getting His Hands Dirty 5/5, Ward
const MICKEY: &str = "14-23"; // Mickey Mouse - Best in Town: HOT DOG

/// Picks the first option; panics if asked to heal an opposing character with Ward.
struct First;
impl Policy for First {
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, _actions: &[Action]) -> usize {
        0
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], _info: &AskInfo) -> Option<usize> {
        for c in options {
            if let Choice::Card(u) = c {
                assert!(
                    !(kind == "heal" && g.c(*u).owner != p && ab::has_ward(g, *u)),
                    "an opposing character with Ward was offered to a heal"
                );
            }
        }
        if options.is_empty() {
            None
        } else {
            Some(0)
        }
    }
}

/// Seat 0 to move on turn 3, both decks holding 4 of each listed card, empty hands and boards.
fn table(ids: &[&str]) -> Game {
    let mut pile: Vec<u16> = vec![];
    for id in ids {
        pile.extend([by_id(id).unwrap_or_else(|| panic!("no card {id}")).idx; 4]);
    }
    while pile.len() < 60 {
        pile.push(by_id(THOMAS).unwrap().idx);
    }
    let mut g = Game::new([&pile, &pile], [Box::new(First), Box::new(First)], 7, Some(0));
    g.setup().unwrap();
    g.begin_turn().unwrap();
    g.active = 1;
    g.begin_turn().unwrap();
    g.active = 0;
    g.begin_turn().unwrap();
    for p in 0..2 {
        for u in g.pl(p).hand.clone() {
            g.move_to(u, Zone::Deck).unwrap();
        }
    }
    g
}

fn put(g: &mut Game, p: u8, id: &str, zone: Zone) -> Uid {
    let want = by_id(id).unwrap().idx;
    let u = *g.pl(p).deck.iter().find(|&&u| g.c(u).d.idx == want).unwrap_or_else(|| panic!("no {id} in the deck"));
    g.move_to(u, zone).unwrap();
    g.cm(u).entered_turn = 0;
    g.refresh_auras();
    u
}

fn ink(g: &mut Game, p: u8, n: usize) {
    for _ in 0..n {
        let u = *g.pl(p).deck.last().unwrap();
        g.move_to(u, Zone::Inkwell).unwrap();
    }
}

#[test]
fn dale_deals_willpower_without_challenger() {
    let mut g = table(&[DALE, LUISA]);
    let luisa = put(&mut g, 0, LUISA, Zone::Play);
    let thomas = put(&mut g, 1, THOMAS, Zone::Play);
    g.cm(thomas).exerted = true;
    // no Dale: strength 0 plus Challenger +2
    assert_eq!(ab::challenge_damage(&g, luisa, true), 2);
    put(&mut g, 0, DALE, Zone::Play);
    // Spike Suit: willpower 3, and Challenger (a strength bonus) no longer counts
    assert_eq!(ab::challenge_damage(&g, luisa, true), 3);
    g.do_action(&Action::Challenge(luisa, thomas)).unwrap();
    assert_eq!(g.c(thomas).damage, 3);
}

#[test]
fn mowgli_reveals_the_hand() {
    let mut g = table(&[MOWGLI]);
    let mowgli = put(&mut g, 0, MOWGLI, Zone::Hand);
    ink(&mut g, 0, 2);
    g.draw(1, 3).unwrap();
    let hand = g.pl(1).hand.clone();
    assert!(hand.iter().all(|&u| !g.pl(1).known_hand.contains(u)));
    g.do_action(&Action::Play(mowgli)).unwrap();
    assert_eq!(g.pl(1).hand.len(), 3, "Thomas is a character: nothing to discard");
    assert!(hand.iter().all(|&u| g.pl(1).known_hand.contains(u)), "the revealed hand is known");
}

#[test]
fn play_counts_are_read_from_the_text() {
    let low = |id: &str| by_id(id).unwrap().text.to_lowercase();
    assert!(!cares_about_plays(&low(MEILIN), true), "an on-play text that mentions a song is not a play count");
    assert!(!cares_about_plays(&low("14-14"), true), "'played 2 or more characters' is not about actions");
    assert!(!cares_about_plays(&low("10-17"), true), "Ariel's song trigger is resolved by the trial, not exempted");
    assert!(cares_about_plays("its own reward {e} — if you've played 2 or more cards this turn, gain 1 lore.", false));
    assert!(cares_about_plays("electric move if you've played a song this turn, this character gains rush this turn.", true));
    assert!(!cares_about_plays("electric move if you've played a song this turn, this character gains rush this turn.", false));
}

#[test]
fn action_with_no_effect_is_pruned_next_to_meilin() {
    let mut g = table(&[WITHER, MEILIN, LENNY]);
    put(&mut g, 0, MEILIN, Zone::Play);
    let wither = put(&mut g, 0, WITHER, Zone::Hand);
    put(&mut g, 1, THOMAS, Zone::Play); // undamaged: To Wither a Flower does nothing
    ink(&mut g, 0, 4);
    let acts = g.legal_actions();
    assert!(acts.contains(&Action::Play(wither)));
    assert!(!prune(&g, 0, &acts, true).contains(&Action::Play(wither)), "a wasted action is not offered to the bot");
    // Lenny readies when an action is played: with him exerted the play does something, so it stays
    let lenny = put(&mut g, 0, LENNY, Zone::Play);
    assert!(!prune(&g, 0, &g.legal_actions(), true).contains(&Action::Play(wither)));
    g.cm(lenny).exerted = true;
    assert!(prune(&g, 0, &g.legal_actions(), true).contains(&Action::Play(wither)));
}

#[test]
fn judy_cannot_heal_an_opposing_ward_character() {
    let mut g = table(&[JUDY, MILO]);
    let milo = put(&mut g, 1, MILO, Zone::Play);
    g.cm(milo).damage = 2;
    let judy = put(&mut g, 0, JUDY, Zone::Hand);
    ink(&mut g, 0, 1);
    g.do_action(&Action::Play(judy)).unwrap(); // First panics if Milo is offered
    assert_eq!(g.c(milo).damage, 2);
}

#[test]
fn hot_dog_gives_both_players_a_drop() {
    let mut g = table(&[MICKEY]);
    let mickey = put(&mut g, 0, MICKEY, Zone::Play);
    g.cm(mickey).exerted = true;
    g.end_turn().unwrap();
    assert_eq!((g.pl(0).ink_drops, g.pl(1).ink_drops), (1, 1));
}

#[test]
fn damage_goes_where_resist_does_not_soak_it() {
    use lorcana::bot::roster;
    const FLASH: &str = "14-171"; // Flash - Efficient Clerk 3/2, 2 lore, Resist +1
    const FIRE: &str = "9-P3-8"; // Strength of a Raging Fire: damage = my characters in play
    let mut g = table(&[FLASH, FIRE]);
    g.policies = [Some(roster::build("mooo", 1).unwrap()), Some(roster::build("mooo", 2).unwrap())];
    put(&mut g, 0, THOMAS, Zone::Play); // one character: 1 damage
    let flash = put(&mut g, 1, FLASH, Zone::Play);
    let thomas = put(&mut g, 1, THOMAS, Zone::Play);
    let fire = put(&mut g, 0, FIRE, Zone::Hand);
    ink(&mut g, 0, 3);
    g.do_action(&Action::Play(fire)).unwrap();
    assert_eq!((g.c(flash).damage, g.c(thomas).damage), (0, 1), "1 damage into Resist +1 would do nothing");
}
