//! Rules invariant check: plays games and checks, at every decision, that the state and the offered moves obey
//! the rules, independently of the code that built them (zones add up, nobody in play has lethal damage, only
//! dry ready characters quest, Evasive / Bodyguard / exerted-only challenges, Ward on choices, one ink a turn).
//!
//! Usage: rulecheck <bots|plays|random> <first-seed> <n-games> [deck-pool] [bot,bot,...]
//!   bots   : the listed bots (default mooo,matt) over the pool's decks (default "proven")
//!   plays  : the same, and also judges the moves picked: winning quests left on the table, challenges that deal
//!            nothing, action cards that change nothing, effects aimed at the wrong side
//!   random : random policies with random 60-card piles of Core cards (a fuzz of every card)
//! Prints each kind of violation with a count and its first example; exit code 1 if any was found.
use std::cell::RefCell;
use std::collections::BTreeMap;
use std::rc::Rc;

use lorcana::abilities as ab;
use lorcana::bot::roster;
use lorcana::cards::{db, deck, deck_pool, CardType};
use lorcana::policy::{AskInfo, Choice, Policy, RandomPolicy};
use lorcana::rng::PyRandom;
use lorcana::state::Zone;
use lorcana::{Action, Game, Uid};

#[derive(Default)]
struct Report {
    /// kind -> (count, first example)
    bad: BTreeMap<String, (u64, String)>,
    decisions: u64,
    game: u64,
    /// (turn, player) of the last ink action, to count inks per turn
    inked: Option<(i32, u8)>,
    /// also judge the moves the policies pick (mode `plays`)
    plays: bool,
    /// label of the game being played (decks), for examples
    label: String,
    /// the last move picked and the state before it: (player, what, snapshot)
    last: Option<(u8, String, Vec<i64>)>,
}

impl Report {
    fn hit(&mut self, kind: &str, g: &Game, detail: String) {
        let e = self.bad.entry(kind.to_string()).or_insert((0, String::new()));
        e.0 += 1;
        if e.0 == 1 {
            e.1 = format!("game {} {} turn {}: {detail}", self.game, self.label, g.turn);
        }
    }
}

type Rep = Rc<RefCell<Report>>;

fn nm(g: &Game, u: Uid) -> String {
    format!("{} [{}]", g.c(u).d.full_name(), g.c(u).d.id)
}

/// Everything that must hold between two actions.
fn check_state(g: &Game, r: &mut Report) {
    let n = g.cards.len();
    let mut seen = vec![0u8; n];
    for p in 0..2u8 {
        let pl = g.pl(p);
        for (z, list) in [
            (Zone::Deck, &pl.deck),
            (Zone::Hand, &pl.hand),
            (Zone::Play, &pl.play),
            (Zone::Inkwell, &pl.inkwell),
            (Zone::Discard, &pl.discard),
        ] {
            for &u in list.iter() {
                seen[u as usize] += 1;
                let c = g.c(u);
                if c.zone != z {
                    r.hit("zone field differs from the list the card is in", g, format!("{} in {:?} list, zone {:?}", nm(g, u), z, c.zone));
                }
                if c.owner != p {
                    r.hit("card in the other player's zone", g, format!("{} owner {} in P{p} {:?}", nm(g, u), c.owner, z));
                }
                if z != Zone::Play {
                    if c.damage != 0 {
                        r.hit("damage on a card outside play", g, format!("{} in {:?}", nm(g, u), z));
                    }
                    if !c.under.is_empty() {
                        r.hit("cards under a card outside play", g, format!("{} in {:?}", nm(g, u), z));
                    }
                    if c.exerted && z != Zone::Inkwell {
                        r.hit("exerted card outside play and inkwell", g, format!("{} in {:?}", nm(g, u), z));
                    }
                }
            }
        }
        // what the search believes about a deck's ends has to be true
        let (kb, kt) = (&pl.known_bottom, &pl.known_top);
        let tail = &pl.deck[pl.deck.len() - kb.len().min(pl.deck.len())..];
        if kb.len() > pl.deck.len()
            || kb.first() == Some(&lorcana::state::HIDDEN)
            || kb.iter().zip(tail).any(|(&k, &d)| k != lorcana::state::HIDDEN && k != d)
        {
            r.hit("known_bottom is not the bottom of the deck", g, format!("{kb:?} vs deck tail {tail:?}"));
        }
        if kt.len() > pl.deck.len() || pl.deck[..kt.len().min(pl.deck.len())] != kt[..] {
            r.hit("known_top is not the top of the deck", g, format!("{kt:?} vs deck top {:?}", &pl.deck[..kt.len().min(pl.deck.len())]));
        }
        for &u in pl.play.iter() {
            let c = g.c(u);
            for &x in c.under.iter() {
                seen[x as usize] += 1;
                if g.c(x).zone != Zone::Under {
                    r.hit("card under another is not in the Under zone", g, format!("{} under {}", nm(g, x), nm(g, u)));
                }
            }
            if c.damage < 0 {
                r.hit("negative damage", g, nm(g, u));
            }
            if matches!(c.d.ctype, CardType::Character | CardType::Location) && c.damage >= ab::willpower(g, u) {
                r.hit("in play with damage >= willpower after a state check", g, format!("{} damage {} willpower {}", nm(g, u), c.damage, ab::willpower(g, u)));
            }
            if c.at >= 0 {
                let l = c.at as Uid;
                let lc = g.c(l);
                if lc.zone != Zone::Play || !lc.d.is(CardType::Location) {
                    r.hit("character at a location that is not in play", g, format!("{} at {}", nm(g, u), nm(g, l)));
                } else if lc.owner != c.owner {
                    r.hit("character at an opposing location", g, format!("{} at {}", nm(g, u), nm(g, l)));
                }
                if !c.d.is_char() {
                    r.hit("non-character at a location", g, nm(g, u));
                }
            }
            if c.entered_turn > g.turn {
                r.hit("entered play in the future", g, nm(g, u));
            }
        }
        if pl.lore < 0 {
            r.hit("negative lore", g, format!("P{p} {}", pl.lore));
        }
        if pl.lore >= 20 {
            r.hit("20 lore and the game goes on", g, format!("P{p} {}", pl.lore));
        }
        if pl.ink_drops < 0 {
            r.hit("negative ink drops", g, format!("P{p}"));
        }
    }
    for (u, &k) in seen.iter().enumerate() {
        if k != 1 {
            let c = &g.cards[u];
            r.hit(
                if k == 0 { "card in no zone" } else { "card in two zones" },
                g,
                format!("{} zone {:?} seen {k}", nm(g, u as Uid), c.zone),
            );
        }
    }
}

/// The offered moves, checked against the rules from scratch.
fn check_actions(g: &Game, p: u8, actions: &[Action], r: &mut Report) {
    let o = 1 - p;
    let ink = g.ink_available(p);
    if actions.is_empty() {
        r.hit("no legal action", g, String::new());
    }
    let mine_in_play = |u: Uid| g.c(u).owner == p && g.c(u).zone == Zone::Play;
    for a in actions {
        match a {
            Action::Ink(u) => {
                if g.pl(p).inked || r.inked == Some((g.turn, p)) {
                    r.hit("second ink in one turn offered", g, nm(g, *u));
                }
                if !matches!(g.c(*u).zone, Zone::Hand | Zone::Discard) || g.c(*u).owner != p {
                    r.hit("ink of a card not in hand", g, nm(g, *u));
                }
            }
            Action::Play(u) => {
                let c = g.c(*u);
                if c.owner != p || !matches!(c.zone, Zone::Hand | Zone::Discard) {
                    r.hit("play of a card not in hand or discard", g, nm(g, *u));
                }
                if c.d.cost > ink + 12 {
                    r.hit("play far above the ink available", g, format!("{} cost {} ink {ink}", nm(g, *u), c.d.cost));
                }
            }
            Action::Shift(u, t, _) => {
                if !mine_in_play(*t) || !g.c(*t).d.is_char() {
                    r.hit("shift onto something that is not my character in play", g, nm(g, *t));
                }
                if g.c(*u).d.shift.is_none() && g.c(*u).d.handwritten {
                    r.hit("shift of a card without Shift", g, nm(g, *u));
                }
            }
            Action::Sing(u, singers) => {
                if !g.c(*u).d.song {
                    r.hit("sing of a non-song", g, nm(g, *u));
                }
                let mut total = 0;
                for &s in singers.iter() {
                    let c = g.c(s);
                    if !mine_in_play(s) || !c.d.is_char() || c.exerted || !g.is_dry(s) {
                        r.hit("singer is not a ready dry character of mine", g, nm(g, s));
                    }
                    total += ab::singer_value(g, s);
                }
                let d = g.c(*u).d;
                let need = if singers.len() > 1 { d.sing_together.unwrap_or(i32::MAX) } else { d.cost };
                if total < need {
                    r.hit("singers below the song's cost", g, format!("{} total {total} need {need}", nm(g, *u)));
                }
            }
            Action::Quest(u) => {
                let c = g.c(*u);
                if !mine_in_play(*u) || !c.d.is_char() {
                    r.hit("quest by something that is not my character in play", g, nm(g, *u));
                }
                if c.exerted {
                    r.hit("quest by an exerted character", g, nm(g, *u));
                }
                if !g.is_dry(*u) && !g.flag(*u, "quest_fresh") {
                    r.hit("quest by a character played this turn", g, nm(g, *u));
                }
                if ab::has_reckless(g, *u) {
                    r.hit("quest by a Reckless character", g, nm(g, *u));
                }
            }
            Action::Challenge(a, t) => {
                let (ac, tc) = (g.c(*a), g.c(*t));
                if !mine_in_play(*a) || !ac.d.is_char() || ac.exerted {
                    r.hit("challenge by something that is not my ready character", g, nm(g, *a));
                }
                if !g.is_dry(*a) && !ab::has_rush(g, *a) {
                    r.hit("challenge by a character played this turn without Rush", g, nm(g, *a));
                }
                if tc.owner != o || tc.zone != Zone::Play || !matches!(tc.d.ctype, CardType::Character | CardType::Location) {
                    r.hit("challenge target is not an opposing character or location in play", g, nm(g, *t));
                }
                if tc.d.is_char() {
                    if !tc.exerted && !ab::can_challenge_ready(g, *a) && !g.flag(*a, "challenge_ready_villain") {
                        r.hit("challenge of a ready character", g, format!("{} -> {}", nm(g, *a), nm(g, *t)));
                    }
                    if !ab::has_bodyguard(g, *t) {
                        // an exerted opposing Bodyguard this attacker could challenge must be chosen instead
                        let evader = ab::has_evasive(g, *a) || ab::has_alert(g, *a);
                        for b in g.chars(o) {
                            if ab::has_bodyguard(g, b)
                                && g.c(b).exerted
                                && (evader || !ab::has_evasive(g, b))
                                && ab::can_be_challenged(g, b, Some(*a))
                            {
                                r.hit("challenge past an exerted Bodyguard", g, format!("{} -> {} past {}", nm(g, *a), nm(g, *t), nm(g, b)));
                                break;
                            }
                        }
                    }
                }
                if ab::has_evasive(g, *t) && !ab::has_evasive(g, *a) && !ab::has_alert(g, *a) {
                    r.hit("challenge of an Evasive character without Evasive or Alert", g, format!("{} -> {}", nm(g, *a), nm(g, *t)));
                }
            }
            Action::Move(u, l) => {
                if !mine_in_play(*u) || !mine_in_play(*l) || !g.c(*l).d.is(CardType::Location) {
                    r.hit("move that is not my character to my location", g, format!("{} -> {}", nm(g, *u), nm(g, *l)));
                }
            }
            Action::Boost(u) | Action::Ability(u, ..) | Action::GenAbility(u, _) => {
                if !mine_in_play(*u) {
                    r.hit("ability of a card that is not mine in play", g, nm(g, *u));
                }
            }
            Action::End => {}
        }
    }
    // Reckless: the turn can't end while a ready Reckless character can challenge
    if actions.contains(&Action::End) {
        for u in g.chars(p) {
            if ab::has_reckless(g, u) && actions.iter().any(|a| matches!(a, Action::Challenge(x, _) if *x == u)) {
                r.hit("end of turn offered while a Reckless character can challenge", g, nm(g, u));
            }
        }
    }
}

struct Checked {
    pol: Box<dyn Policy>,
    rep: Rep,
    name: String,
}

/// What an action card can change: lore, hand and deck sizes, and every card's zone, damage, exerted state and
/// modifiers (ink and the cards that paid for the play left out).
fn snapshot(g: &Game) -> Vec<i64> {
    snapshot_after(g, &[], None)
}

/// The snapshot as it would be once `played_by` has played a card from hand into the discard with `singers` exerted.
fn snapshot_after(g: &Game, singers: &[Uid], played_by: Option<u8>) -> Vec<i64> {
    let mut v = Vec::with_capacity(g.cards.len() * 2 + 8);
    for p in 0..2u8 {
        let pl = g.pl(p);
        let k = (played_by == Some(p)) as i64;
        v.extend([pl.lore as i64, pl.hand.len() as i64 - k, pl.deck.len() as i64, pl.discard.len() as i64 + k, pl.play.len() as i64, pl.inkwell.len() as i64]);
        v.push(pl.discounts.len() as i64 + pl.class_discounts.len() as i64 + pl.type_discounts.len() as i64);
        v.push(pl.no_actions_until as i64 * 4 + pl.no_challenges_until as i64);
        for &u in pl.play.iter() {
            let c = g.c(u);
            v.push(u as i64);
            v.push(c.damage as i64 * 1000 + (c.exerted || singers.contains(&u)) as i64 * 100 + c.under.len() as i64);
            v.push(c.tmp.0.iter().map(|x| x.1 as i64 + x.0.len() as i64 * 7).sum::<i64>() + c.mods.iter().map(|m| m.amount as i64 * 13 + m.key.len() as i64).sum::<i64>());
            v.push(c.at as i64);
        }
    }
    v.push(g.turn_fx.len() as i64);
    v.push(g.locks.len() as i64);
    v
}

/// Moves no player would make on purpose, whatever the plan.
fn judge_move(g: &Game, p: u8, actions: &[Action], i: usize, name: &str, r: &mut Report) {
    r.last = None;
    match &actions[i] {
        Action::End => {
            let lore: i32 = actions.iter().map(|a| if let Action::Quest(u) = a { ab::lore_value(g, *u) } else { 0 }).sum();
            if lore > 0 && g.pl(p).lore + lore >= 20 {
                r.hit(&format!("{name}: ended the turn with the winning quests on the table"), g, format!("lore {} + {lore} questable", g.pl(p).lore));
            }
        }
        Action::Challenge(a, t) if g.c(*t).d.is_char() => {
            let dealt = (ab::challenge_damage(g, *a, true) - ab::resist(g, *t)).max(0);
            let taken = (ab::challenge_damage(g, *t, false) - ab::resist(g, *a)).max(0);
            if dealt == 0 && taken > 0 {
                r.hit(&format!("{name}: challenge that deals 0 damage and takes damage"), g, format!("{} -> {} takes {taken}", nm(g, *a), nm(g, *t)));
            }
        }
        Action::Play(u) | Action::Sing(u, _) if g.c(*u).d.is(CardType::Action) => {
            // after the play the state should differ by more than the card, its payment and its singers
            let singers: &[Uid] = if let Action::Sing(_, x) = &actions[i] { x } else { &[] };
            let snap = snapshot_after(g, singers, Some(p));
            r.last = Some((p, format!("{} by P{p}", nm(g, *u)), snap));
        }
        _ => {}
    }
}

/// Target picks on the wrong side of the table.
fn judge_choice(g: &Game, p: u8, kind: &'static str, options: &[Choice], pick: Option<usize>, name: &str, r: &mut Report) {
    // free value turned down: a card to take from a look or the discard, an optional draw with a deck to draw from
    let none = match pick {
        None => true,
        Some(i) => options[i] == Choice::Bool(false),
    };
    if none && !options.is_empty() && matches!(kind, "look_take" | "return_to_hand" | "may_draw" | "may_take_revealed" | "return_song") && g.pl(p).deck.len() > 8 {
        r.hit(&format!("{name}: free card turned down ({kind})"), g, format!("{} options", options.len()));
    }
    let Some(i) = pick else { return };
    let Choice::Card(u) = options[i] else { return };
    let mine = |c: &Choice| matches!(c, Choice::Card(x) if g.c(*x).owner == p && g.c(*x).zone == Zone::Play);
    let theirs = |c: &Choice| matches!(c, Choice::Card(x) if g.c(*x).owner != p && g.c(*x).zone == Zone::Play);
    if g.c(u).zone != Zone::Play {
        return;
    }
    let harm = matches!(kind, "damage" | "banish" | "debuff" | "debuff_strength" | "bounce" | "shuffle_away");
    // Support onto an opposing character is a real line (push it to 5 strength for a "banish 5 or more"), so not here
    let help = matches!(kind, "buff" | "heal" | "ready_target" | "pump_alien");
    if harm && g.c(u).owner == p && options.iter().any(theirs) {
        r.hit(&format!("{name}: harmful effect ({kind}) aimed at its own card with an opposing target on offer"), g, nm(g, u));
    }
    if help && g.c(u).owner != p && options.iter().any(mine) {
        r.hit(&format!("{name}: helpful effect ({kind}) given to an opposing card with an own target on offer"), g, nm(g, u));
    }
}

impl Policy for Checked {
    fn typed_decisions(&self) -> bool {
        self.pol.typed_decisions()
    }
    fn tracks_calls(&self) -> bool {
        self.pol.tracks_calls()
    }
    fn has_decide(&self) -> bool {
        self.pol.has_decide()
    }
    fn has_prefer(&self) -> bool {
        self.pol.has_prefer()
    }
    fn mulligan(&mut self, g: &Game, p: u8, hand: &[Uid]) -> Vec<Uid> {
        self.pol.mulligan(g, p, hand)
    }
    fn choose_action(&mut self, g: &Game, p: u8, actions: &[Action]) -> usize {
        {
            let mut r = self.rep.borrow_mut();
            r.decisions += 1;
            check_state(g, &mut r);
            check_actions(g, p, actions, &mut r);
        }
        let plays = self.rep.borrow().plays;
        if plays {
            let mut r = self.rep.borrow_mut();
            if let Some((q, what, snap)) = r.last.take() {
                if q == p && snap == snapshot(g) {
                    r.hit(&format!("{}: action card played that changed nothing", self.name), g, what);
                }
            }
        }
        let i = self.pol.choose_action(g, p, actions);
        if matches!(actions[i], Action::Ink(_)) {
            self.rep.borrow_mut().inked = Some((g.turn, p));
        }
        if plays {
            let mut r = self.rep.borrow_mut();
            judge_move(g, p, actions, i, &self.name, &mut r);
        }
        i
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        {
            // Ward: an effect of mine can't choose an opposing card with Ward
            let mut r = self.rep.borrow_mut();
            for c in options {
                if let Choice::Card(u) = c {
                    let cc = g.c(*u);
                    if cc.owner != p && cc.zone == Zone::Play && cc.d.is_char() && ab::has_ward(g, *u) {
                        let src = info.src.map(|s| nm(g, s)).unwrap_or_default();
                        r.hit(&format!("Ward character offered to the opponent's choice ({kind})"), g, format!("{} src {src}", nm(g, *u)));
                    }
                }
            }
        }
        let x = self.pol.choose(g, p, kind, options, info);
        if self.rep.borrow().plays {
            judge_choice(g, p, kind, options, x, &self.name, &mut self.rep.borrow_mut());
        }
        x
    }
    fn decide(&mut self, g: &Game, p: u8, kind: &'static str, default: bool, uid: Option<Uid>) -> bool {
        self.pol.decide(g, p, kind, default, uid)
    }
    fn prefer(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Uid], default: Uid) -> Uid {
        self.pol.prefer(g, p, kind, options, default)
    }
    fn last_ask(&self) -> Option<usize> {
        self.pol.last_ask()
    }
    fn options_shrunk(&mut self, asks: &[usize], len: usize) {
        self.pol.options_shrunk(asks, len)
    }
}

fn random_pile(rng: &mut PyRandom) -> Vec<u16> {
    let pool: Vec<u16> = db().cards.iter().filter(|c| !c.legacy).map(|c| c.idx).collect();
    let mut v = Vec::with_capacity(60);
    for _ in 0..15 {
        let c = pool[rng.randbelow(pool.len())];
        v.extend([c; 4]);
    }
    v
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let mode = args.get(1).map(String::as_str).unwrap_or("bots");
    let seed0: u64 = args.get(2).and_then(|x| x.parse().ok()).unwrap_or(1);
    let n: u64 = args.get(3).and_then(|x| x.parse().ok()).unwrap_or(100);
    let pool = deck_pool(args.get(4).map(String::as_str).unwrap_or(""));
    let bots: Vec<String> = args.get(5).map(String::as_str).unwrap_or("mooo,matt").split(',').map(String::from).collect();
    let rep: Rep = Rc::new(RefCell::new(Report::default()));
    rep.borrow_mut().plays = mode == "plays";
    let (mut ended, mut turns, mut timeouts, mut decked) = (0u64, 0u64, 0u64, 0u64);
    for s in seed0..seed0 + n {
        rep.borrow_mut().game = s;
        rep.borrow_mut().inked = None;
        rep.borrow_mut().last = None;
        let mut rng = PyRandom::new(s);
        let (na, nb) = (bots[(s % bots.len() as u64) as usize].clone(), bots[((s / bots.len() as u64) % bots.len() as u64) as usize].clone());
        let (a, b, pa, pb): (Vec<u16>, Vec<u16>, Box<dyn Policy>, Box<dyn Policy>) = if mode == "random" {
            (
                random_pile(&mut rng),
                random_pile(&mut rng),
                Box::new(RandomPolicy::new(s * 1000 + 1, None)),
                Box::new(RandomPolicy::new(s * 1000 + 2, None)),
            )
        } else {
            let da = &pool[rng.randbelow(pool.len())];
            let dbk = &pool[rng.randbelow(pool.len())];
            (
                deck(da).expect("unknown deck"),
                deck(dbk).expect("unknown deck"),
                {
                    rep.borrow_mut().label = format!("({na} {da} vs {nb} {dbk})");
                    roster::build(&na, s * 1000 + 1).unwrap()
                },
                roster::build(&nb, s * 1000 + 2).unwrap(),
            )
        };
        let pols: [Box<dyn Policy>; 2] =
            [Box::new(Checked { pol: pa, rep: rep.clone(), name: na }), Box::new(Checked { pol: pb, rep: rep.clone(), name: nb })];
        let mut g = Game::new([&a, &b], pols, s, Some((s % 2) as u8));
        let w = g.play_game();
        check_state_end(&g, &mut rep.borrow_mut());
        ended += 1;
        turns += g.turn as u64;
        match w {
            None => timeouts += 1,
            Some(x) if g.pl(x).lore < 20 => decked += 1,
            _ => {}
        }
    }
    let r = rep.borrow();
    println!(
        "{ended} games, {turns} turns, {} decisions checked, {decked} games lost on an empty deck, {timeouts} with no winner",
        r.decisions
    );
    if r.bad.is_empty() {
        println!("no violations");
        return;
    }
    for (k, (c, ex)) in r.bad.iter() {
        println!("{c:>8}  {k}\n          first: {ex}");
    }
    std::process::exit(1);
}

/// At the end of a game only the zone bookkeeping must hold (the winning move stops mid-resolution).
fn check_state_end(g: &Game, r: &mut Report) {
    let mut seen = vec![0u8; g.cards.len()];
    for p in 0..2u8 {
        let pl = g.pl(p);
        for list in [&pl.deck, &pl.hand, &pl.play, &pl.inkwell, &pl.discard] {
            for &u in list.iter() {
                seen[u as usize] += 1;
            }
        }
        for &u in pl.play.iter() {
            for &x in g.c(u).under.iter() {
                seen[x as usize] += 1;
            }
        }
    }
    for (u, &k) in seen.iter().enumerate() {
        // a card that was resolving when the game ended is in no list
        if k > 1 || (k == 0 && g.cards[u].zone != Zone::Resolving) {
            r.hit("card count off at the end of the game", g, format!("{} seen {k} zone {:?}", nm(g, u as Uid), g.cards[u].zone));
        }
    }
}
