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

#[test]
fn damage_skips_lilos_extra_layers() {
    use lorcana::bot::roster;
    const LILO: &str = "11-195"; // Lilo - Bundled Up 1/2, 2 lore: takes no damage the first time each opposing turn
    const FIRE: &str = "9-P3-8";
    let mut g = table(&[LILO, FIRE]);
    g.policies = [Some(roster::build("mooo", 1).unwrap()), Some(roster::build("mooo", 2).unwrap())];
    put(&mut g, 0, THOMAS, Zone::Play);
    let lilo = put(&mut g, 1, LILO, Zone::Play);
    let thomas = put(&mut g, 1, THOMAS, Zone::Play);
    assert!(ab::shielded(&g, lilo) && !ab::shielded(&g, thomas));
    let fire = put(&mut g, 0, FIRE, Zone::Hand);
    ink(&mut g, 0, 3);
    g.do_action(&Action::Play(fire)).unwrap();
    assert_eq!((g.c(lilo).damage, g.c(thomas).damage), (0, 1), "the damage would have been prevented on Lilo");
    assert!(ab::shielded(&g, lilo), "her shield was not used up");
}

/// A card both players watched go to the bottom (or top) of a deck is still there in every world the search
/// imagines, and a shuffle of that deck forgets it.
#[test]
fn search_remembers_cards_put_on_the_bottom_or_top() {
    use lorcana::bot::search::determinize;
    use lorcana::rng::PyRandom;
    let mut g = table(&[MILO]);
    let tucked = put(&mut g, 1, MILO, Zone::Play);
    let second = put(&mut g, 1, THOMAS, Zone::Play);
    // Hades / Above the Crowd: from play to the bottom of its owner's deck
    for u in [tucked, second] {
        g.move_to(u, Zone::Deck).unwrap();
        g.put_bottom(1, &[u]);
    }
    assert_eq!(g.pl(1).known_bottom, vec![tucked, second]);
    let topped = put(&mut g, 1, MILO, Zone::Play);
    g.move_to(topped, Zone::Deck).unwrap();
    g.on_top(topped);
    assert_eq!(g.pl(1).known_top, vec![topped]);
    assert_eq!(g.pl(1).known_bottom, vec![tucked, second]);
    g.draw(1, 7).unwrap();
    assert!(g.pl(1).known_top.is_empty(), "the top card was drawn");
    let mut in_hand = 0;
    for seed in 0..200 {
        let mut h = g.clone_with([Box::new(First), Box::new(First)]);
        determinize(&mut h, 0, &mut PyRandom::new(seed));
        let pl = h.pl(1);
        assert_eq!(pl.hand.len(), 7);
        assert_eq!(pl.deck.len(), g.pl(1).deck.len());
        assert_eq!(&pl.deck[pl.deck.len() - 2..], &[tucked, second], "seed {seed}");
        assert!(pl.deck.iter().all(|&u| h.c(u).zone == Zone::Deck) && pl.hand.iter().all(|&u| h.c(u).zone == Zone::Hand));
        in_hand += pl.hand.contains(&topped) as usize;
    }
    assert!(in_hand > 0 && in_hand < 200, "a drawn card is hidden again: {in_hand}");
    // a facedown card put under them (the rest of a look at the top) moves them up one place
    let facedown = g.pl(1).deck[0];
    g.put_bottom(1, &[facedown]);
    assert_eq!(g.pl(1).known_bottom, vec![tucked, second, lorcana::state::HIDDEN]);
    for seed in 0..50 {
        let mut h = g.clone_with([Box::new(First), Box::new(First)]);
        determinize(&mut h, 0, &mut PyRandom::new(seed));
        let d = &h.pl(1).deck;
        assert_eq!(&d[d.len() - 3..d.len() - 1], &[tucked, second], "seed {seed}");
    }
    // drawing a tucked card (or shuffling) ends the knowledge
    g.move_to(second, Zone::Hand).unwrap();
    assert_eq!(g.pl(1).known_bottom, vec![tucked, lorcana::state::HIDDEN]);
    g.move_to(tucked, Zone::Hand).unwrap();
    assert!(g.pl(1).known_bottom.is_empty());
}

/// Places where the engine or a bot reads card text instead of simulating. Each list is the full set of cards the
/// match touches today, checked against the printed cards: a new card that lands in one of them fails here and
/// gets read by a person.
#[test]
fn text_matches_are_pinned() {
    use lorcana::cards::db;
    use lorcana::generic::{abil, sees_own_banish};
    let mut got: Vec<(&str, bool)> = vec![];
    for d in db().py_order.iter() {
        if let Some(a) = abil(d.idx) {
            for ab in a.trig("your_banished") {
                got.push((d.id, sees_own_banish(ab)));
            }
        }
    }
    got.sort();
    let mut want = vec![
        ("10-116", true),  // David Xanatos: "whenever one of your characters is banished"
        ("11-158", true),  // Belle - Snowfield Strategist: "one of your characters" (she inks herself too)
        ("12-119", false), // Babyhead: "your other characters"
        ("3-78", false),   // Lyle Tiberius Rourke: other
        ("5-100", true),   // Emerald Chromicon (an item)
        ("7-12", false),   // Wendy Darling: other
        ("7-27", false),   // Wreck-It Ralph: other
        ("8-194", false),  // Vinnie: other
        ("8-22", true),    // Tramp: "one of your characters"
    ];
    want.sort();
    assert_eq!(got, want, "a 'your character is banished' ability was added or changed: read its printed text");

    use lorcana::bot::plan::digs_text;
    let text = |id: &str| by_id(id).unwrap().text;
    assert!(!digs_text(text("10-173")), "Goliath - Clan Leader: only 'they draw'");
    assert!(!digs_text(text("10-167")), "Ink Amplifier: triggers on an opponent's draw");
    assert!(digs_text(text("13-20")), "Jasmine: each player draws a card");
    assert!(digs_text(text("12-2")), "Monterey Jack: top card into your hand");
}

#[test]
fn thunderbolt_gives_deities_challenger() {
    const BOLT: &str = "10-197"; // He Hurled His Thunderbolt: 4 damage; your Deity characters gain Challenger +2
    const HERMES: &str = "10-112"; // a Deity
    let mut g = table(&[BOLT, HERMES, MILO]);
    put(&mut g, 0, MILO, Zone::Play); // 5 willpower: takes the 4 damage (the test policy picks the first option)
    let hermes = put(&mut g, 0, HERMES, Zone::Play);
    let mine = put(&mut g, 0, THOMAS, Zone::Play);
    let theirs = put(&mut g, 1, HERMES, Zone::Play);
    let target = put(&mut g, 1, THOMAS, Zone::Play);
    g.cm(target).exerted = true;
    let before = ab::challenge_damage(&g, hermes, true);
    let bolt = put(&mut g, 0, BOLT, Zone::Hand);
    ink(&mut g, 0, 4);
    g.do_action(&Action::Play(bolt)).unwrap();
    assert_eq!(ab::challenge_damage(&g, hermes, true), before + 2);
    assert_eq!(g.c(mine).tmp.get("challenger"), 0, "not a Deity");
    assert_eq!(g.c(theirs).tmp.get("challenger"), 0, "not mine");
}

/// `First`, but answers the sim's fixed-rule choices its own way: `no` kinds get the opposite yes/no, and a
/// `prefer` gets an option other than the default.
struct Contrary;
impl Policy for Contrary {
    fn typed_decisions(&self) -> bool {
        true
    }
    fn has_decide(&self) -> bool {
        true
    }
    fn has_prefer(&self) -> bool {
        true
    }
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, _actions: &[Action]) -> usize {
        0
    }
    fn choose(&mut self, _g: &Game, _p: u8, _kind: &'static str, options: &[Choice], _info: &AskInfo) -> Option<usize> {
        (!options.is_empty()).then_some(0)
    }
    fn decide(&mut self, _g: &Game, _p: u8, _kind: &'static str, default: bool, _uid: Option<Uid>) -> bool {
        !default
    }
    fn prefer(&mut self, _g: &Game, _p: u8, _kind: &'static str, options: &[Uid], default: Uid) -> Uid {
        *options.iter().find(|&&u| u != default).unwrap_or(&default)
    }
}

/// Choices the sim used to make by a fixed rule now pass through the policy (Policy::decide / Policy::prefer):
/// the default answer is the old rule, and a policy may answer differently.
#[test]
fn fixed_rule_choices_reach_the_policy() {
    const BELLE: &str = "11-158"; // Snowfield Strategist: may ink a banished character of yours
    const PALS: &str = "13-59"; // Aladdin & Genie: SLEIGHT OF HAND
    const LUISA: &str = "12-60"; // Confident Climber: I CAN TAKE IT
    for contrary in [false, true] {
        let mut g = table(&[BELLE, PALS, LUISA, MILO]);
        if contrary {
            g.policies[0] = Some(Box::new(Contrary));
        }
        // Belle: inks the banished character by default, may leave it
        put(&mut g, 0, BELLE, Zone::Play);
        let thomas = put(&mut g, 0, THOMAS, Zone::Play);
        g.banish(thomas).unwrap();
        assert_eq!(g.c(thomas).zone, if contrary { Zone::Discard } else { Zone::Inkwell });

        // Sleight of Hand: by default keeps cheap cards (no draw); told to bottom them, draws that many plus 1
        let pals = put(&mut g, 0, PALS, Zone::Hand);
        put(&mut g, 0, THOMAS, Zone::Hand);
        put(&mut g, 0, THOMAS, Zone::Hand);
        ink(&mut g, 0, 6);
        g.do_action(&Action::Play(pals)).unwrap();
        assert_eq!(g.pl(0).hand.len(), if contrary { 3 } else { 2 });

        // Luisa: takes 1 damage from her most valuable damaged ally by default, or from the one the policy names
        let luisa = put(&mut g, 0, LUISA, Zone::Play);
        let a = put(&mut g, 0, THOMAS, Zone::Play);
        let b = put(&mut g, 0, MILO, Zone::Play);
        g.cm(a).damage = 1;
        g.cm(b).damage = 1;
        let act = g
            .legal_actions()
            .into_iter()
            .find(|x| matches!(x, Action::Ability(u, ..) | Action::GenAbility(u, ..) if *u == luisa))
            .expect("I CAN TAKE IT is on offer");
        g.do_action(&act).unwrap();
        assert_eq!(g.c(luisa).damage, 1);
        let from_default = if g.c(a).damage == 0 { a } else { b };
        if !contrary {
            assert_eq!(from_default, b, "Milo is worth more than Thomas");
        } else {
            assert_eq!(from_default, a, "the policy picked the other one");
        }
    }
}

/// Wasabi's TWIN BLADES says "another chosen character", with no "may": when the opponent has no other character
/// to choose, one of ours takes the damage.
#[test]
fn twin_blades_must_hit_someone() {
    const WASABI: &str = "14-125"; // Called into Battle 4/5
    let mut g = table(&[WASABI]);
    let wasabi = put(&mut g, 0, WASABI, Zone::Play);
    let mine = put(&mut g, 0, THOMAS, Zone::Play);
    let theirs = put(&mut g, 1, THOMAS, Zone::Play);
    g.cm(theirs).exerted = true;
    let n = ab::strength(&g, wasabi, true);
    g.do_action(&Action::Challenge(wasabi, theirs)).unwrap();
    assert_eq!(g.c(theirs).zone, Zone::Discard);
    assert_eq!(g.c(wasabi).damage, n, "Wasabi survives it (5 willpower), Thomas (4) would not");
    assert_eq!(g.c(mine).damage, 0);
    // with a second opposing character it goes there, as before
    let mut g = table(&[WASABI]);
    let wasabi = put(&mut g, 0, WASABI, Zone::Play);
    let theirs = put(&mut g, 1, THOMAS, Zone::Play);
    let other = put(&mut g, 1, THOMAS, Zone::Play);
    g.cm(theirs).exerted = true;
    g.do_action(&Action::Challenge(wasabi, theirs)).unwrap();
    assert_eq!((g.c(wasabi).damage, g.c(other).zone), (0, Zone::Discard));
}

const REMEMBER: &str = "14-29"; // Remember Me: play characters from your discard this turn, exerted, one per name
const JEBIDIAH: &str = "12-117"; // Jebidiah Farnsworth - Cookie, cost 2
const HERCULES: &str = "12-123"; // Hercules - Young Rescuer, cost 2
const TIME_TO_GO: &str = "10-131"; // Time to Go!: banish a character of yours, draw 2 (3 with a card under it)

#[test]
fn remember_me_plays_from_discard_exerted_once_per_name() {
    let mut g = table(&[REMEMBER, JEBIDIAH, HERCULES]);
    let rm = put(&mut g, 0, REMEMBER, Zone::Hand);
    let j1 = put(&mut g, 0, JEBIDIAH, Zone::Discard);
    let j2 = put(&mut g, 0, JEBIDIAH, Zone::Discard);
    let herc = put(&mut g, 0, HERCULES, Zone::Discard);
    ink(&mut g, 0, 12);
    assert!(!g.legal_actions().iter().any(|a| matches!(a, Action::Play(u) if *u == j1 || *u == j2)));
    g.do_action(&Action::Play(rm)).unwrap();
    let acts = g.legal_actions();
    let jeb = [j1, j2].into_iter().find(|&u| acts.contains(&Action::Play(u))).expect("Jebidiah playable from discard");
    g.do_action(&Action::Play(jeb)).unwrap();
    assert_eq!(g.c(jeb).zone, Zone::Play);
    assert!(g.c(jeb).exerted, "played from the discard: enters exerted");
    let acts = g.legal_actions();
    assert!(!acts.iter().any(|a| matches!(a, Action::Play(u) if g.c(*u).d.name == "Jebidiah Farnsworth")),
        "no second Jebidiah this turn");
    assert!(acts.contains(&Action::Play(herc)), "another name is still playable");
    // the lock ends with the turn
    g.end_turn().unwrap();
    g.begin_turn().unwrap();
    assert!(!g.turn_fx.iter().any(|&(q, _)| q == 2));
}

#[test]
fn time_to_go_banishes_own_and_draws_two() {
    let mut g = table(&[TIME_TO_GO, JEBIDIAH]);
    let jeb = put(&mut g, 0, JEBIDIAH, Zone::Play);
    let ttg = put(&mut g, 0, TIME_TO_GO, Zone::Hand);
    ink(&mut g, 0, 3);
    g.do_action(&Action::Play(ttg)).unwrap();
    assert_eq!(g.c(jeb).zone, Zone::Discard);
    assert_eq!(g.pl(0).hand.len(), 2);
}
