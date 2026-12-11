//! ai.GreedyPolicy: one-step scoring of a move on a copy of the game, the ink choice, and the rules for choices
//! inside effects (targets, "you may", modes), with the default features
//! (DEFAULT_ON: ink_far, choice_v2, combo14, ink_v2, keep_play) and weights (eval.rs).
//!
//! Python's copies of the game hand the policy itself to the copy (`h.policies = [self, _QuickPolicy()]`) and
//! flip `self.simulating` while it runs. Here the copy gets a `SimPolicy` carrying the same flags, which is the
//! same thing: inside a copy the policy is only asked about effect choices, which read nothing else.

use std::collections::VecDeque;

use super::eval::{self, char_value, char_value_static, evaluate};
use super::nets;
use crate::abilities as ab;
use crate::cards::{CardDef, CardType};
use crate::custom::kit;
use crate::game::{Action, Game};
use crate::generic::{self as gn, Ctx};
use crate::policy::{AskInfo, Choice, Modes, Policy};
use crate::state::{Uid, Zone};

pub const MMS: &str = "10-97";
pub const WITHER: &str = "13-101";
pub const CIRCLE: &str = "9-26";
pub const PHILLIP: &str = "9-73";
pub const CHART_TOPPER: &str = "9-77";
pub const RETRO_DEVICE: &str = "11-100";
/// cards whose effect banishes a chosen character with 5+ strength
pub const STRENGTH_REMOVAL: [&str; 3] = ["13-15", "14-206", "2-31"];
pub const STRENGTH_REMOVAL_MIN: i32 = 5;

fn d(g: &Game, u: Uid) -> &'static CardDef {
    g.c(u).d
}

fn str_removal(id: &str) -> bool {
    STRENGTH_REMOVAL.contains(&id)
}

/// Index of the End action (Python's stand-in policies answer ("end",)).
pub fn end_index(actions: &[Action]) -> usize {
    actions.iter().position(|a| matches!(a, Action::End)).unwrap_or(actions.len() - 1)
}

// ---------------------------------------------------------------- set 14 combos (ai.combo14_payoff)
const AFTER_CHAR: &[&str] = &["Judy Hopps - Always Vigilant", "Judy Hopps - Day Camp Instructor", "Clawhauser - Safety Officer",
    "Nick Wilde - Toy Drive Officer"];
const RAGING_FIRE: &str = "Strength of a Raging Fire";
const PINGERS: &[&str] = &["Don Karnage - Debonair Pirate", "Berlioz - Tiny Rascal", "Pirate Plane", "Malicious, Mean, and Scary",
    "Horace - Clumsy Clod"];
const DAMAGED_PAYOFF: &[&str] = &["Prince Phillip - Vanquisher of Foes", "To Wither a Flower", "Horace - Clumsy Clod", "Air Drop",
    "Mim's Malice", "Shere Khan - Fearsome Tiger"];
const FINISHERS: &[&str] = &["Air Drop", "Horace - Clumsy Clod", "Berlioz - Tiny Rascal", "Pirate Plane", "Mim's Malice",
    "Jousting Match", "Angel - Experiment 624"];
const REDUCERS: &[&str] = &["Pluto - Friendly Pooch", "Grandmother Willow - Ancient Advisor", "Aurora - Holding Court"];
const DROP_MAKERS: &[&str] = &["Shere Khan - Opportunistic Tycoon", "Merlin - Ink Drop Tinkerer", "Baymax - Lab Assistant",
    "Fred - Awesome Boss", "Meilin Lee - Ecstatic Fan", "Mickey Mouse - Best in Town"];
const DROP_PAYOFF: &[&str] = &["Jousting Match", "Wasabi - Future Thinker", "Madam Mim - Resourceful Trickster",
    "Madam Mim - Bauble Chaser", "Sir Kay - Determined to Win", "Wasabi - Called into Battle"];
const MILLERS: &[&str] = &["Rivera Family Photo", "Héctor Rivera - Street Musician", "Though I Have to Say Goodbye"];
const DISCARD10: &[&str] = &["Dante - Loyal Alebrije", "Dante - Strange and Endearing", "Pepita - Imelda's Right Hand",
    "Everyone Knows Juanita", "Rivera Family Photo"];
const SONG_PAYOFF: &[&str] = &["Aurora - Delightful Musician"];
const SONG_SINGERS: &[&str] = &["Miguel Rivera - Street Musician", "Héctor Rivera - Gone to Pieces", "Powerline - Megastar",
    "Meilin Lee - Ecstatic Fan"];
const GARGOYLE_ENABLERS: &[&str] = &["Demona - Imperious Spellcaster", "Goliath - Transformed Warrior",
    "Demona - Scourge of the Wyvern Clan", "Shere Khan - Khan Industries CEO"];

/// ai._act_name: full name of the card an action uses (played, sung, shifted, activated, questing, challenging)
fn act_name(g: &Game, a: &Action) -> Option<&'static str> {
    match a {
        Action::Play(u) | Action::Sing(u, _) | Action::Shift(u, ..) | Action::Ability(u, ..) | Action::GenAbility(u, _)
        | Action::Quest(u) | Action::Challenge(u, _) => Some(d(g, *u).full()),
        _ => None,
    }
}

#[derive(Clone, Copy)]
enum PayTest {
    Is(&'static [&'static str]),
    IsOne(&'static str),
    Pinger,
    KarnageShift,
    Reducer,
    SongSinger,
    ChartTopper,
    Discard10,
    ChallengeOrQuest,
}

fn in_set(set: &[&str], name: &Option<&'static str>) -> bool {
    name.is_some_and(|n| set.contains(&n))
}

impl PayTest {
    fn check(&self, h: &Game, b: &Action) -> bool {
        let name = act_name(h, b);
        let k = b.kind();
        let play_like = matches!(k, "play" | "shift" | "sing");
        match self {
            PayTest::Is(set) => in_set(set, &name) && play_like,
            PayTest::IsOne(n) => name.as_deref() == Some(*n) && play_like,
            PayTest::Pinger => (in_set(DAMAGED_PAYOFF, &name) && k != "challenge") || k == "challenge",
            PayTest::KarnageShift => k == "shift" && name.as_deref() == Some("Don Karnage - Debonair Pirate"),
            PayTest::Reducer => {
                matches!(k, "play" | "shift") && {
                    let dd = d(h, nets::act_card(b).unwrap());
                    dd.is_char() && dd.cost >= 2
                }
            }
            PayTest::SongSinger => matches!(k, "quest" | "sing") || in_set(DROP_PAYOFF, &name),
            PayTest::ChartTopper => k == "quest" && name.as_deref() == Some("Max Goof - Chart Topper"),
            PayTest::Discard10 => in_set(DISCARD10, &name),
            PayTest::ChallengeOrQuest => matches!(k, "challenge" | "quest"),
        }
    }
}

/// ai.combo14_payoff: the payoff tests for a set 14 combo set-up, or None.
fn combo14_payoff(g: &Game, p: u8, a: &Action) -> Option<Vec<PayTest>> {
    let name = act_name(g, a)?;
    let pl = g.pl(p);
    let u = nets::act_card(a).unwrap();
    let dd = d(g, u);
    let hand: Vec<&'static str> = pl.hand.iter().filter(|&&x| x != u).map(|&x| d(g, x).full()).collect();
    let board: Vec<&'static str> = pl.play.iter().map(|&x| d(g, x).full()).collect();
    let any = |v: &[&'static str], set: &[&str]| v.iter().any(|n| set.contains(n));
    let is_play = matches!(a, Action::Play(_) | Action::Shift(..));
    let n = name;
    let mut tests = vec![];
    if is_play && dd.is_char() && !AFTER_CHAR.contains(&n) && pl.chars_played == 0 && any(&hand, AFTER_CHAR) {
        tests.push(PayTest::Is(AFTER_CHAR));
    }
    if is_play && dd.is_char() && hand.iter().any(|&x| x == RAGING_FIRE) {
        tests.push(PayTest::IsOne(RAGING_FIRE));
    }
    if (is_play && PINGERS.contains(&n)) || (matches!(a, Action::Sing(..)) && PINGERS.contains(&n)) {
        tests.push(PayTest::Pinger);
    }
    if matches!(a, Action::Challenge(..)) && any(&hand, FINISHERS) {
        tests.push(PayTest::Is(FINISHERS));
    }
    if is_play && n == "Don Karnage - Khan's Courier" && hand.iter().any(|&x| x == "Don Karnage - Debonair Pirate") {
        tests.push(PayTest::KarnageShift);
    }
    if REDUCERS.contains(&n) && (matches!(a, Action::Ability(..) | Action::GenAbility(..) | Action::Quest(_)) || is_play) {
        tests.push(PayTest::Reducer);
    }
    if dd.song && (matches!(a, Action::Sing(..)) || is_play) {
        if dd.cost <= 3 && any(&hand, SONG_PAYOFF) {
            tests.push(PayTest::Is(SONG_PAYOFF));
        }
        if any(&board, SONG_SINGERS) {
            tests.push(PayTest::SongSinger);
        }
    }
    if is_play && n == "Max Goof - Karaoke Star" && board.iter().any(|&x| x == "Max Goof - Chart Topper") {
        tests.push(PayTest::ChartTopper);
    }
    if DROP_MAKERS.contains(&n) && is_play && any(&hand, DROP_PAYOFF) {
        tests.push(PayTest::Is(DROP_PAYOFF));
    }
    if MILLERS.contains(&n) && pl.discard.len() >= 6 && (any(&hand, DISCARD10) || any(&board, DISCARD10)) {
        tests.push(PayTest::Discard10);
    }
    if GARGOYLE_ENABLERS.contains(&n) {
        tests.push(PayTest::ChallengeOrQuest);
    }
    if tests.is_empty() {
        None
    } else {
        Some(tests)
    }
}

// ---------------------------------------------------------------- keep values (ink and discard choices)
const KEY_CARDS: &[(&str, f64)] = &[
    ("9-26", 5.0), ("10-97", 3.5), ("13-101", 2.0), ("9-73", 2.5), ("10-197", 2.0), ("2-201", 1.5), ("9-P3-8", 1.5),
    ("2-31", 1.5), ("13-15", 1.0), ("14-206", 1.0), ("14-88", 2.0), ("14-94", 1.0),
];
const COMBO_PARTNERS: &[(&str, &[&str])] = &[
    (CIRCLE, &[PHILLIP, "12-82", "11-122", "12-125"]),
    (PHILLIP, &[MMS, WITHER, CIRCLE, "14-88"]),
    (MMS, &[PHILLIP, WITHER, "12-125"]),
    (WITHER, &[MMS, "14-88"]),
    ("14-88", &[PHILLIP, WITHER]),
    ("11-100", &["11-122", "12-125", "12-82", PHILLIP]),
    ("12-125", &["11-100", "11-122"]),
    ("11-122", &["11-100", "12-125"]),
    (CHART_TOPPER, &[MMS, WITHER, "11-94", "14-96", "12-95"]),
];

/// ai.ink_card_value(d)
fn ink_card_value(dd: &CardDef) -> f64 {
    if dd.is_char() {
        return char_value_static(dd);
    }
    1.6 + 1.0 * dd.cost as f64
}

/// ai.combo_keep_bonus
fn combo_keep_bonus(g: &Game, p: u8, u: Uid, hand: &[Uid]) -> f64 {
    let dd = d(g, u);
    let mut base = KEY_CARDS.iter().find(|x| x.0 == dd.id).map(|x| x.1).unwrap_or(0.0);
    let partners = COMBO_PARTNERS.iter().find(|x| x.0 == dd.id).map(|x| x.1);
    let tag_keep = super::irtags::w().tag_keep;
    if base == 0.0 && partners.is_none() && tag_keep != 0.0 {
        // the generic form of KEY_CARDS (DEVEN, roadmap step 7): removal, draw and cheat cards from their IR tags
        base = tag_keep * super::irtags::tag_keep_value(dd.id);
    }
    if base == 0.0 && partners.is_none() {
        return 0.0;
    }
    if let Some(parts) = partners {
        if base == 0.0 {
            base = 2.0;
        }
        let seen = hand.iter().filter(|&&x| x != u).chain(g.pl(p).play.iter()).any(|&x| parts.contains(&d(g, x).id));
        base *= if seen { 1.0 } else { 0.5 };
    }
    let dup = hand.iter().filter(|&&x| d(g, x).id == dd.id).count() as i32;
    base * if dup <= 1 { 1.0 } else { 1.0 / (2 * dup - 1) as f64 }
}

// ---------------------------------------------------------------- song engine keep (opt-in, Rust only)
thread_local! {
    static SONG_KEEP_W: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// Weight of the song-engine keep bonus in the ink choice on this thread (BotConfig.song_keep; 0 = off).
pub fn song_keep_w() -> f64 {
    SONG_KEEP_W.with(|c| c.get())
}

pub fn set_song_keep_w(w: f64) {
    SONG_KEEP_W.with(|c| c.set(w));
}

fn mentions_song(dd: &CardDef) -> bool {
    !dd.song && dd.text.to_ascii_lowercase().contains("song")
}

/// Song-engine keep bonus (0 or 1) for card u of player p. Spectated human control decks (results/control-human)
/// keep their cheap songs and the cards that find, return or reward songs (Max Goof - Rebellious Teen inked 17% by
/// humans vs 76% by the bot). Applies only when p's own cards hold 6+ songs costing 4 or less and 4+ other cards
/// whose text mentions songs; read from card text, so no card names.
pub fn song_keep(g: &Game, p: u8, u: Uid) -> f64 {
    let dd = d(g, u);
    let cheap_song = |x: &CardDef| x.song && x.cost <= 4;
    if !cheap_song(dd) && !mentions_song(dd) {
        return 0.0;
    }
    let pl = g.pl(p);
    let all = pl.deck.iter().chain(&pl.hand).chain(&pl.play).chain(&pl.inkwell).chain(&pl.discard);
    let (mut songs, mut payoffs) = (0, 0);
    for &x in all {
        let xd = d(g, x);
        if cheap_song(xd) {
            songs += 1;
        } else if mentions_song(xd) {
            payoffs += 1;
        }
    }
    if songs >= 6 && payoffs >= 4 { 1.0 } else { 0.0 }
}

// ---------------------------------------------------------------- draw keep (opt-in, Rust only)
thread_local! {
    static DRAW_KEEP_W: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// Weight of the draw keep bonus in the ink choice on this thread (BotConfig.draw_keep; 0 = off).
pub fn draw_keep_w() -> f64 {
    DRAW_KEEP_W.with(|c| c.get())
}

pub fn set_draw_keep_w(w: f64) {
    DRAW_KEEP_W.with(|c| c.set(w));
}

/// Draw keep bonus (0 or 1): an action or song whose text draws cards or puts a card into your hand. In Hayden's own
/// replays (full hands, results/spectate-2026-12-10/draw.md) the bot inked Strike a Good Match 2.2x as often as the
/// human and Ohana Means Family 3x, and cast them far less. Read from card text, so no card names.
pub fn draw_keep(g: &Game, u: Uid) -> f64 {
    let dd = d(g, u);
    if !dd.is(CardType::Action) {
        return 0.0;
    }
    let t = dd.text.to_ascii_lowercase();
    if t.contains("draw") || t.contains("into your hand") {
        1.0
    } else {
        0.0
    }
}

/// Draw play bonus (BotConfig.draw_play): 1 for an action or song that draws or puts a card into your hand, 0.5 for
/// a character or item that does it when played (Hayden, 2026-12-11: value draw cards higher on every deck).
pub fn draw_play(g: &Game, u: Uid) -> f64 {
    if draw_keep(g, u) > 0.0 {
        return 1.0;
    }
    let t = d(g, u).text.to_ascii_lowercase();
    if t.contains("when you play this") && (t.contains("draw") || t.contains("into your hand")) {
        0.5
    } else {
        0.0
    }
}

// ---------------------------------------------------------------- sweeper pair keep (opt-in, Rust only)
thread_local! {
    static SWEEP_KEEP_W: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// Weight of the sweeper-pair keep value in the ink and discard choices on this thread (BotConfig.sweep_keep;
/// 0 = off).
pub fn sweep_keep_w() -> f64 {
    SWEEP_KEEP_W.with(|c| c.get())
}

pub fn set_sweep_keep_w(w: f64) {
    SWEEP_KEEP_W.with(|c| c.set(w));
}

/// Sweeper-pair keep value of card u for player p, for a deck that holds the cheap sweeper pair
/// (mullmodel::deck_has_combo: Malicious, Mean, and Scary puts 1 damage on each opposing character, To Wither a
/// Flower deals 2 more to each damaged one; read from card text). Against Amber/Steel the bot inked Malicious in
/// half of its games and threw To Wither a Flower to a "draw, then discard" effect three times out of four
/// (results/er-vs-as-human), where spectated Emerald/Ruby players ink Malicious 7 times in 32 and cast it 2.5x as
/// often as the bot on the same turns. The value: 1 for either half of the pair, plus 0.5 for each opposing
/// character in play that the pair would banish (3 damage), up to 2 more. 0 for other cards and other decks.
pub fn sweep_keep(g: &Game, p: u8, u: Uid) -> f64 {
    use super::mullmodel::{cheap_sweeper, deals_damage, deck_has_combo, needs_damage};
    let id = d(g, u).id;
    if !cheap_sweeper(id) || !(needs_damage(id) || deals_damage(id)) || !deck_has_combo(g, p) {
        return 0.0;
    }
    let kills = g.chars(1 - p).iter().filter(|&&x| ab::willpower(g, x) - g.c(x).damage <= 3).count();
    1.0 + 0.5 * kills.min(4) as f64
}

// ---------------------------------------------------------------- discount fuel keep (opt-in, Rust only)
thread_local! {
    static FUEL_KEEP_W: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// Weight of the discount-fuel keep value in the ink choice on this thread (BotConfig.fuel_keep; 0 = off).
pub fn fuel_keep_w() -> f64 {
    FUEL_KEEP_W.with(|c| c.get())
}

pub fn set_fuel_keep_w(w: f64) {
    FUEL_KEEP_W.with(|c| c.set(w));
}

/// Discount-fuel keep value (0 or 1) of card u for player p in the ink choice: 1 for an action that costs 3 or less
/// while p still has, in hand or deck, a character that costs 1 less "for each action card in your discard" (Olaf -
/// Snowman of Action; read from card text). Each such action cast or sung is 1 ink off that character, so it is
/// worth more played than inked. Spectated Emerald/Ruby players have 3.8 actions in the discard at the start of
/// their turn 4 and 5.5 at turn 5; the bot has 2.4 and 4.0 against Amber/Steel (results/er-vs-as-human).
pub fn fuel_keep(g: &Game, p: u8, u: Uid) -> f64 {
    let dd = d(g, u);
    if !dd.is(CardType::Action) || dd.cost > 3 {
        return 0.0;
    }
    let pl = g.pl(p);
    let payoff = pl.hand.iter().chain(&pl.deck).any(|&x| {
        let xd = d(g, x);
        xd.is_char() && xd.text.to_ascii_lowercase().contains("for each action card in your discard")
    });
    if payoff { 1.0 } else { 0.0 }
}

// ---------------------------------------------------------------- recursion keep (opt-in, Rust only)
thread_local! {
    static RECUR_W: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// Weight of the recursion keep value in the ink choice on this thread (BotConfig.recur; 0 = off).
pub fn recur_w() -> f64 {
    RECUR_W.with(|c| c.get())
}

pub fn set_recur_w(w: f64) {
    RECUR_W.with(|c| c.set(w));
}

/// What a "return a ... card from your discard to your hand" ability can bring back, read from the card text:
/// Some((kind, max cost)) with kind "song", "character", "action", "item" or "" (any card). None if it has none.
fn recur_target(dd: &CardDef) -> Option<(&'static str, i32)> {
    let t = dd.text.to_ascii_lowercase();
    let i = t.find("from your discard to your hand")?;
    let head = &t[..i];
    let start = head.rfind("return").unwrap_or(0);
    let clause = &head[start..];
    let kind = ["song", "character", "action", "item"].into_iter().find(|k| clause.contains(&format!("{k} card"))).unwrap_or("");
    let max_cost = clause
        .find("cost ")
        .and_then(|j| clause[j + 5..].split_whitespace().next())
        .and_then(|n| n.parse::<i32>().ok())
        .filter(|_| clause.contains("or less"))
        .unwrap_or(99);
    Some((kind, max_cost))
}

fn recur_fits(x: &CardDef, kind: &str, max_cost: i32) -> bool {
    let k = match kind {
        "song" => x.song,
        "character" => x.is_char(),
        "action" => x.is(CardType::Action),
        "item" => x.is(CardType::Item),
        _ => true,
    };
    k && x.cost <= max_cost
}

/// Recursion keep value of card u for player p: the keep value (ink_card_value + combo bonus) of the best card its
/// "return ... from your discard to your hand" ability could bring back now, or half of the best one still in the
/// deck when nothing fits in the discard yet. Humans keep Max Goof - Rebellious Teen (it returns Malicious) and ink
/// it 17% of the time; the bot inked it 76% (results/control-human). 0 for cards without such an ability.
pub fn recur_keep(g: &Game, p: u8, u: Uid, hand: &[Uid]) -> f64 {
    let Some((kind, max_cost)) = recur_target(d(g, u)) else { return 0.0 };
    let pl = g.pl(p);
    let val = |x: Uid| ink_card_value(d(g, x)) + combo_keep_bonus(g, p, x, hand);
    let best = |zone: &[Uid]| zone.iter().copied().filter(|&x| x != u && recur_fits(d(g, x), kind, max_cost)).map(val).fold(0.0, f64::max);
    let now = best(&pl.discard);
    if now > 0.0 { now } else { 0.5 * best(&pl.deck) }
}

/// GreedyPolicy.keep_values(g, p, hand, ink_now, v2): how much we want to keep each card (lowest = ink / discard).
pub struct KeepValues<'a> {
    g: &'a Game,
    p: u8,
    hand: Vec<Uid>,
    ink_now: i32,
    v2: bool,
    needed: Vec<Uid>,
}

pub fn keep_values<'a>(g: &'a Game, p: u8, hand: &[Uid], ink_now: i32, v2: bool) -> KeepValues<'a> {
    let mut needed: Vec<Uid> = vec![];
    for t in 1..=4 {
        let level = ink_now + t;
        let cands: Vec<Uid> = hand
            .iter()
            .copied()
            .filter(|&u| !needed.contains(&u) && (d(g, u).cost == level || d(g, u).shift.is_some_and(|s| s != 0 && s == level)))
            .collect();
        if let Some(b) = kit::max_by(&cands, |u| char_value_static(d(g, u))) {
            needed.push(b);
        }
    }
    // keep_play
    if !needed.iter().any(|&u| d(g, u).cost <= ink_now + 1) {
        let now: Vec<Uid> = hand
            .iter()
            .copied()
            .filter(|&u| !needed.contains(&u) && d(g, u).is_char() && d(g, u).cost <= ink_now + 1)
            .collect();
        if !now.is_empty() && hand.len() >= 2 {
            needed.push(kit::max_by(&now, |u| (d(g, u).cost, char_value_static(d(g, u)))).unwrap());
        }
    }
    KeepValues { g, p, hand: hand.to_vec(), ink_now, v2, needed }
}

impl KeepValues<'_> {
    fn base(&self, u: Uid) -> f64 {
        let g = self.g;
        let dd = d(g, u);
        let mut v = if self.v2 { ink_card_value(dd) } else { char_value_static(dd) };
        if self.v2 {
            v += combo_keep_bonus(g, self.p, u, &self.hand) * 1.0;
        }
        if self.needed.contains(&u) {
            v += 4.0;
        }
        if dd.evasive || dd.bodyguard {
            v += 1.0;
        }
        // ink_far
        let ink_after = self.ink_now + 1;
        if !(dd.song && (dd.cost <= 4 || (self.v2 && dd.sing_together.is_some_and(|x| x != 0)))) {
            v -= 0.8 * (6.min((dd.cost - ink_after - 1).max(0))) as f64;
        }
        let dup = self.hand.iter().filter(|&&h| d(g, h).id == dd.id).count() as i32;
        v -= 0.6 * (dup - 1) as f64;
        v
    }

    /// the keep value of card u (with the human ink model, weight human_ink)
    pub fn get(&self, u: Uid) -> f64 {
        let dd = d(self.g, u);
        let copies = self.hand.iter().filter(|&&h| d(self.g, h).id == dd.id).count() as i32;
        let w = song_keep_w();
        let mut sk = if w != 0.0 && self.v2 { w * song_keep(self.g, self.p, u) } else { 0.0 };
        let dw = draw_keep_w();
        if dw != 0.0 {
            sk += dw * draw_keep(self.g, u);
        }
        let sw = sweep_keep_w();
        if sw != 0.0 {
            sk += sw * sweep_keep(self.g, self.p, u);
        }
        let fw = fuel_keep_w();
        if fw != 0.0 {
            sk += fw * fuel_keep(self.g, self.p, u);
        }
        let rw = recur_w();
        if rw != 0.0 {
            sk += rw * recur_keep(self.g, self.p, u, &self.hand);
        }
        // hand-aware human ink model (bot/handink.rs, opt-in BotConfig.hand_ink) in place of the card-only one
        let (hw, hb) = super::handink::cfg();
        if hw != 0.0 && self.v2 {
            return hb * self.base(u) - hw * super::handink::score(self.g, u, &self.hand, self.ink_now) + sk;
        }
        self.base(u) - eval::HUMAN_INK * nets::ink_score(dd.id, dd.cost, copies, self.ink_now) + sk
    }
}

// ---------------------------------------------------------------- the policy
#[derive(Clone, Debug)]
pub struct SupportPlan {
    pub turn: i32,
    pub p: u8,
    pub target: Uid,
    pub line: VecDeque<Action>,
}

/// GreedyPolicy's state: the simulating flags (and the committed Support line of the real player).
#[derive(Clone, Debug, Default)]
pub struct Greedy {
    pub simulating: bool,
    pub simulating_support: bool,
    pub support_plan: Option<SupportPlan>,
    /// GreedyPolicy.feat switches beyond the defaults (DEVEN's roadmap step 8); copies of the game this policy
    /// plays in carry them, as Python hands the policy itself to its copies
    pub feat: Feat,
    /// GreedyPolicy._in_may: inside a "may_rollout" trial, a nested "may" falls back to the ink rule
    pub in_may: bool,
    /// the policy's own ability weights (self.w["c_abil"], self.w["tag_keep"]), in force while it decides
    pub w: super::irtags::AbilW,
}

/// Opt-in GreedyPolicy features (lorcana/ai.py `feat`), off by default.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Feat {
    /// "search_targets": replay the resolving effect on a copy once per candidate target (best 4 by the polarity
    /// prior) and keep the best position (`search_decision`)
    pub search_targets: bool,
    /// "may_rollout": inside look-ahead copies, try "you may" effects both ways (one level deep) instead of the
    /// ink rule
    pub may_rollout: bool,
}

/// What a choice picked, before it becomes an index into the options.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Pick {
    None,
    Card(Uid),
    Bool(bool),
    Int(i32),
    Str(&'static str),
}

fn to_index(options: &[Choice], pick: Pick) -> Option<usize> {
    let c = match pick {
        Pick::None => return None,
        Pick::Card(u) => Choice::Card(u),
        Pick::Bool(b) => Choice::Bool(b),
        Pick::Int(i) => Choice::Int(i),
        Pick::Str(x) => Choice::Str(x),
    };
    options.iter().position(|o| *o == c)
}

fn card_pick(u: Option<Uid>) -> Pick {
    u.map(Pick::Card).unwrap_or(Pick::None)
}

/// A copy of the game's stand-in policy: GreedyPolicy's effect choices with these flags, never asked to act.
pub struct SimPolicy(pub Greedy);

impl Policy for SimPolicy {
    fn typed_decisions(&self) -> bool {
        true
    }
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, actions: &[Action]) -> usize {
        end_index(actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        // GreedyPolicy.choose runs under the policy's own weights (_with_w)
        let w = self.0.w;
        super::irtags::with_w(w, || self.0.choose(g, p, kind, options, info))
    }
}

thread_local! {
    static SEARCHED: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// Effect choices answered by `search_decision` on this thread so far (feature "search_targets").
pub fn searched_choices() -> u64 {
    SEARCHED.with(|c| c.get())
}

/// ai._Answer: a copy's stand-in for `search_decision`: answers the first choice that offers card `u` with `u`, and
/// every other choice like the quick policy (default weights, not simulating).
pub struct Answer {
    u: Uid,
    used: bool,
    quick: Greedy,
}

impl Answer {
    pub fn new(u: Uid) -> Answer {
        Answer { u, used: false, quick: Greedy::default() }
    }
}

impl Policy for Answer {
    fn typed_decisions(&self) -> bool {
        true
    }
    fn mulligan(&mut self, _g: &Game, _p: u8, _hand: &[Uid]) -> Vec<Uid> {
        vec![]
    }
    fn choose_action(&mut self, _g: &Game, _p: u8, actions: &[Action]) -> usize {
        end_index(actions)
    }
    fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        if !self.used {
            // PY_QUIRK: Python's `u in options` also matches a mode number or a bool equal to the uid
            let u = self.u as i32;
            let hit = options.iter().position(|o| match *o {
                Choice::Card(x) => x as i32 == u,
                Choice::Int(i) => i == u,
                Choice::Bool(b) => b as i32 == u,
                Choice::Str(_) => false,
            });
            if let Some(i) = hit {
                self.used = true;
                return Some(i);
            }
        }
        let w = self.quick.w;
        super::irtags::with_w(w, || self.quick.choose(g, p, kind, options, info))
    }
}

/// _QuickPolicy(): default greedy choices, not simulating
pub fn quick() -> Box<dyn Policy> {
    Box::new(SimPolicy(Greedy::default()))
}

fn quick_sim() -> Box<dyn Policy> {
    Box::new(SimPolicy(Greedy { simulating: true, ..Default::default() }))
}

impl Greedy {
    /// [self (simulating) if q == p else _QuickPolicy() for q in range(2)]
    pub fn sim_pols(&self, p: u8, support: bool) -> [Box<dyn Policy>; 2] {
        let me: Box<dyn Policy> =
            Box::new(SimPolicy(Greedy { simulating: true, simulating_support: support, support_plan: None, feat: self.feat, in_may: self.in_may, w: self.w }));
        if p == 0 {
            [me, quick()]
        } else {
            [quick(), me]
        }
    }

    fn sim_copy(&self, g: &Game, p: u8) -> Game {
        g.clone_with(self.sim_pols(p, self.simulating_support))
    }

    /// GreedyPolicy._score_single
    pub fn score_single(&self, g: &Game, p: u8, a: &Action) -> f64 {
        let mut h = self.sim_copy(g, p);
        let _ = h.do_action(a);
        evaluate(&h, p)
    }

    /// GreedyPolicy._score_combo with a set 14 payoff test
    fn score_combo(&self, g: &Game, p: u8, a: &Action, pay: &[PayTest]) -> f64 {
        let mut h = self.sim_copy(g, p);
        if h.do_action(a).is_err() {
            return evaluate(&h, p);
        }
        let mut best = -1e18f64;
        for b in h.legal_actions() {
            if !pay.iter().any(|t| t.check(&h, &b)) {
                continue;
            }
            let mut k = self.sim_copy(&h, p);
            let _ = k.do_action(&b);
            let v = evaluate(&k, p);
            if v > best {
                best = v;
            }
        }
        best
    }

    /// GreedyPolicy.score_action
    pub fn score_action(&self, g: &Game, p: u8, a: &Action) -> f64 {
        let mut sc = self.score_single(g, p, a);
        if let Some(pay) = combo14_payoff(g, p, a) {
            let c = self.score_combo(g, p, a, &pay);
            if c > sc {
                sc = c;
            }
        }
        sc
    }

    /// GreedyPolicy.ink_stop
    pub fn ink_stop(&self, g: &Game, p: u8) -> bool {
        let hand = &g.pl(p).hand;
        let ink_now = g.pl(p).inkwell.len() as i32;
        let max_cost = hand.iter().map(|&u| d(g, u).cost).max().unwrap_or(0);
        let stop_early = ink_now >= 5 && max_cost <= ink_now && hand.len() <= 3;
        let mut cap = 7;
        if eval::INK_BIG {
            let big: Vec<i32> = hand.iter().map(|&u| d(g, u)).filter(|dd| !dd.song && dd.cost > ink_now).map(|dd| dd.cost).collect();
            if !big.is_empty() && hand.len() >= 2 {
                cap = cap.max((*big.iter().max().unwrap()).min(9));
            }
        }
        ink_now >= cap || stop_early
    }

    /// The card to ink, by keep value (GreedyPolicy.choose_ink after its "stop inking" checks), as an index
    /// into `inks`.
    pub fn ink_pick(&self, g: &Game, p: u8, inks: &[Action]) -> usize {
        let hand = g.pl(p).hand.clone();
        let ink_now = g.pl(p).inkwell.len() as i32;
        let kv = keep_values(g, p, &hand, ink_now, true);
        let ink_uid = |a: &Action| nets::act_card(a).unwrap();
        let mut extra = vec![0.0f64; inks.len()];
        let use_extra = eval::INK_VNET != 0.0 && !self.simulating;
        if use_extra && inks.len() > 1 {
            let net = nets::ink_vnet();
            let z0 = net.logit(g, p);
            for (i, a) in inks.iter().enumerate() {
                let mut h = g.clone_with([quick(), quick()]);
                let _ = h.move_to(ink_uid(a), Zone::Inkwell);
                extra[i] = 0.0 + eval::INK_VNET * 10.0 * (z0 - net.logit(&h, p));
            }
        }
        let idx: Vec<usize> = (0..inks.len()).collect();
        if use_extra {
            kit::min_by(&idx, |i| kv.get(ink_uid(&inks[i])) + extra[i]).unwrap()
        } else {
            kit::min_by(&idx, |i| kv.get(ink_uid(&inks[i]))).unwrap()
        }
    }

    // ---- choices inside effects
    pub fn choose(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<usize> {
        let pick = self.choose_pick(g, p, kind, options, info);
        to_index(options, pick)
    }

    fn cards(options: &[Choice]) -> Vec<Uid> {
        options.iter().filter_map(|c| if let Choice::Card(u) = c { Some(*u) } else { None }).collect()
    }

    /// GreedyPolicy._choose
    pub fn choose_pick(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Pick {
        if let Some(dflt) = info.default {
            return self.hoisted(g, p, kind, info, dflt);
        }
        if self.feat.search_targets && !self.simulating {
            if let Some(u) = self.search_decision(g, p, kind, options, info) {
                return Pick::Card(u);
            }
        }
        let o = Game::opp(p);
        let may = info.may;
        let opts = Self::cards(options);
        let cv = |u: Uid| char_value(g, u, 0.0);
        match kind {
            "may_draw" | "may_ink_top" => return Pick::Bool(true),
            "bodyguard_exert" | "enter_exerted" => {
                let u = info.uid.unwrap();
                return Pick::Bool(!eval::threatened_ex(g, u, None, None, false, true));
            }
            "may_take_revealed" => return Pick::Bool(true),
            "debuff_strength" => {
                return card_pick(kit::max_by(&opts, |u| (!g.c(u).exerted, ab::strength(g, u, false))));
            }
            "banish" => {
                let theirs: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner == o).collect();
                if !theirs.is_empty() {
                    return card_pick(kit::max_by(&theirs, cv));
                }
                return if may { Pick::None } else { card_pick(kit::min_by(&opts, cv)) };
            }
            "damage" => {
                let amt = info.amount.unwrap_or(0);
                let theirs: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner == o).collect();
                if !theirs.is_empty() {
                    let kills: Vec<Uid> = theirs
                        .iter()
                        .copied()
                        .filter(|&u| !ab::shielded(g, u) && amt - ab::resist(g, u) >= ab::willpower(g, u) - g.c(u).damage)
                        .collect();
                    // no kill: at least hit something the damage lands on (Resist can soak all of it, and
                    // Lilo - Bundled Up ignores the first damage each opposing turn)
                    let hurt: Vec<Uid> =
                        theirs.iter().copied().filter(|&u| !ab::shielded(g, u) && amt > ab::resist(g, u)).collect();
                    let pool = if !kills.is_empty() {
                        kills
                    } else if !hurt.is_empty() {
                        hurt
                    } else {
                        theirs
                    };
                    return card_pick(kit::max_by(&pool, cv));
                }
                return card_pick(kit::max_by(&opts, |u| ab::willpower(g, u) - g.c(u).damage));
            }
            "heal" => {
                let mine: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner == p).collect();
                if !mine.is_empty() {
                    return card_pick(kit::max_by(&mine, |u| g.c(u).damage));
                }
                return card_pick(kit::min_by(&opts, |u| g.c(u).damage));
            }
            "discard_from_opponent" => return card_pick(kit::max_by(&opts, |u| d(g, u).cost)),
            "dino_banish" => {
                let pairs: Vec<(Uid, Uid)> =
                    info.pairs.unwrap_or(&[]).iter().copied().filter(|x| opts.contains(&x.0)).collect();
                if !pairs.is_empty() {
                    let best = kit::max_by(&pairs, |x| (char_value_static(d(g, x.1)) - cv(x.0), d(g, x.1).cost)).unwrap();
                    return Pick::Card(best.0);
                }
                return card_pick(kit::min_by(&opts, cv));
            }
            "dino_play" => return card_pick(kit::max_by(&opts, |u| (char_value_static(d(g, u)), d(g, u).cost))),
            "cauldron" => {
                let theirs: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner == o).collect();
                if theirs.is_empty() {
                    return Pick::None;
                }
                let chars: Vec<Uid> = theirs.iter().copied().filter(|&u| d(g, u).is_char()).collect();
                let pool = if chars.is_empty() { theirs } else { chars };
                return card_pick(kit::max_by(&pool, |u| d(g, u).cost));
            }
            "discard_own" => {
                // choice_v2
                let hand = g.pl(p).hand.clone();
                let kv = keep_values(g, p, &hand, g.pl(p).inkwell.len() as i32, true);
                let circle = hand.iter().any(|&u| d(g, u).id == CIRCLE);
                let disc_val = |u: Uid| {
                    let dd = d(g, u);
                    let mut v = kv.get(u);
                    if circle && dd.is_char() && dd.cost >= 7 && dd.id != CIRCLE {
                        v -= 8.0;
                    }
                    v
                };
                return card_pick(kit::min_by(&opts, disc_val));
            }
            "keep_card" => return card_pick(kit::max_by(&opts, |u| d(g, u).cost)),
            "return_to_hand" | "look_take" => {
                let ink = g.pl(p).inkwell.len() as i32;
                let val = |u: Uid| {
                    let dd = d(g, u);
                    dd.cost + dd.lore * 2 - if dd.cost > ink + 2 { 3 } else { 0 }
                };
                return card_pick(kit::max_by(&opts, val));
            }
            "support" => {
                let amount = info.amount.unwrap_or(0);
                if let Some(t) = self.support_for_removal(g, p, &opts, amount) {
                    return Pick::Card(t);
                }
                for &u in &opts {
                    if g.c(u).owner != p {
                        continue;
                    }
                    let c = g.c(u);
                    if c.exerted || !g.can_challenge_now(u) || c.d.cant_challenge {
                        continue;
                    }
                    for t in g.challenge_targets(u) {
                        let need = ab::willpower(g, t) - g.c(t).damage + ab::resist(g, t);
                        let have = ab::strength(g, u, true);
                        if have < need && need <= have + amount {
                            return Pick::Card(u);
                        }
                    }
                }
                return Pick::None;
            }
            "discard_song_draw2" => return card_pick(kit::min_by(&opts, |u| d(g, u).cost)),
            "return_song" => {
                let opp_chars = g.chars(o);
                let song_val = |u: Uid| {
                    let dd = d(g, u);
                    if dd.id == "10-97" {
                        let weak = opp_chars.iter().filter(|&&x| ab::willpower(g, x) - g.c(x).damage <= 1).count() as i32;
                        return (1 + 2 * weak) as f64 + 0.5 * opp_chars.len() as f64;
                    }
                    1.0 + 0.1 * dd.cost as f64
                };
                return card_pick(kit::max_by(&opts, song_val));
            }
            "play_from_discard" => {
                if !self.simulating {
                    return card_pick(sim_pick(g, p, &opts, |h, u| h.enter_play(u, None)));
                }
                return card_pick(kit::max_by(&opts, |u| char_value_static(d(g, u))));
            }
            "bounce" => {
                let theirs: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner == o).collect();
                if theirs.is_empty() {
                    // forced with only our own characters left: give up the least valuable one
                    return if may { Pick::None } else { card_pick(kit::min_by(&opts, cv)) };
                }
                let best =
                    kit::max_by(&theirs, |u| cv(u) + 0.3 * d(g, u).cost as f64 + 0.5 * g.c(u).under.len() as f64).unwrap();
                return if !may || cv(best) + 0.3 * d(g, best).cost as f64 >= 3.0 { Pick::Card(best) } else { Pick::None };
            }
            "bounce_own" => {
                let doomed = doomed_this_turn(g, p, &opts);
                if !doomed.is_empty() {
                    return card_pick(kit::max_by(&doomed, |u| cv(u) + 0.3 * d(g, u).cost as f64));
                }
                // forced: the cheapest character to replay
                return if may { Pick::None } else { card_pick(kit::min_by(&opts, |u| (d(g, u).cost, cv(u)))) };
            }
            "shuffle_away" => {
                let back: Vec<Uid> = g.pl(o).discard.iter().copied().filter(|&u| d(g, u).is_char()).collect();
                let mut back_v = 0.0;
                let mut first = true;
                for &u in &back {
                    let v = char_value_static(d(g, u));
                    if first || v > back_v {
                        back_v = v;
                        first = false;
                    }
                }
                let val = |u: Uid| cv(u) + 0.3 * d(g, u).cost as f64 + 0.5 * g.c(u).under.len() as f64;
                let best = kit::max_by(&opts, val).unwrap();
                return if val(best) > back_v + 1.0 { Pick::Card(best) } else { Pick::None };
            }
            "song_from_discard" => return card_pick(best_replayed_song(g, p, &opts)),
            "pump_alien" => {
                return card_pick(opts.iter().copied().find(|&u| !g.c(u).exerted));
            }
            _ => {}
        }
        self.choose_generic(g, p, kind, options, info)
    }

    /// GreedyPolicy._choose_generic: choices asked by abilities parsed from card text
    fn choose_generic(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Pick {
        let o = Game::opp(p);
        let may = info.may;
        if matches!(kind, "may_effect" | "may_pay" | "may_discard_for") {
            return Pick::Bool(self.may_choice(g, p, kind, info));
        }
        if kind == "choose_mode" {
            let mut best = options[0];
            let mut best_v = -1e18f64;
            for &opt in options {
                let Choice::Int(i) = opt else { continue };
                let mut h = self.sim_copy(g, p);
                let src = info.src.unwrap();
                let _ = match info.modes.expect("choose_mode without modes") {
                    Modes::Generic(modes) => {
                        let mut ctx = Ctx::default();
                        gn::run_effects(&mut h, src, p, modes.at(i as usize), &mut ctx)
                    }
                    Modes::Snowman { worst } => {
                        if i == 0 {
                            kit::lore(&mut h, Game::opp(p), 3);
                            Ok(())
                        } else if h.c(worst).zone == Zone::Play {
                            kit::to_bottom(&mut h, worst)
                        } else {
                            Ok(())
                        }
                    }
                };
                let v = evaluate(&h, p);
                if v > best_v {
                    best = opt;
                    best_v = v;
                }
            }
            return match best {
                Choice::Int(i) => Pick::Int(i),
                _ => Pick::None,
            };
        }
        if options.is_empty() {
            return Pick::None;
        }
        let opts = Self::cards(options);
        let val = |u: Uid| {
            if d(g, u).is_char() {
                char_value(g, u, 0.0)
            } else {
                1.0 + 0.4 * d(g, u).cost as f64
            }
        };
        match kind {
            "debuff" | "banish_target" => {
                let mut theirs: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner == o).collect();
                let cant = |w: &str| info.cant.is_some_and(|c| c.contains_str(w));
                if !theirs.is_empty() && cant("ready") {
                    let ex: Vec<Uid> = theirs.iter().copied().filter(|&u| g.c(u).exerted).collect();
                    if !ex.is_empty() {
                        theirs = ex;
                    }
                } else if !theirs.is_empty() && (info.exert || cant("quest") || cant("challenge") || cant("quest or challenge")) {
                    let rd: Vec<Uid> = theirs.iter().copied().filter(|&u| !g.c(u).exerted).collect();
                    if !rd.is_empty() {
                        theirs = rd;
                    }
                }
                if !theirs.is_empty() {
                    return card_pick(kit::max_by(&theirs, val));
                }
                if may {
                    Pick::None
                } else {
                    card_pick(kit::min_by(&opts, val))
                }
            }
            "buff" => {
                let mine: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner == p).collect();
                if !mine.is_empty() {
                    return card_pick(buff_target(g, p, &mine, info, val));
                }
                if may {
                    Pick::None
                } else {
                    card_pick(kit::min_by(&opts, val))
                }
            }
            "ready_target" => {
                let mine: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner == p && g.c(u).exerted).collect();
                if !mine.is_empty() {
                    return card_pick(kit::max_by(&mine, |u| ab::lore_value(g, u)));
                }
                if may {
                    Pick::None
                } else {
                    from_choice(options[0])
                }
            }
            "banish_own" | "exert_own" | "ink_own" => card_pick(kit::min_by(&opts, val)),
            "scry_top" => {
                let mut hand = g.pl(p).hand.clone();
                hand.extend_from_slice(&opts);
                let kv = keep_values(g, p, &hand, g.pl(p).inkwell.len() as i32, false);
                card_pick(kit::max_by(&opts, |u| kv.get(u)))
            }
            "play_free" => card_pick(kit::max_by(&opts, |u| d(g, u).cost)),
            "ink_from_hand" => {
                let hand = g.pl(p).hand.clone();
                let kv = keep_values(g, p, &hand, g.pl(p).inkwell.len() as i32, false);
                card_pick(kit::min_by(&opts, |u| kv.get(u)))
            }
            _ => choose_by_polarity(g, p, kind, options, info, val),
        }
    }

    /// GreedyPolicy._hoisted: choices that hand-written cards used to make by a fixed rule (roadmap step 2). The
    /// rule's answer is the default; kinds with a better answer than the rule get it here.
    fn hoisted(&mut self, g: &Game, p: u8, kind: &'static str, info: &AskInfo, dflt: Option<Choice>) -> Pick {
        if crate::decision::effect(kind, info) == Some("exert_inkwell") {
            // Sulley - Protective Monster: exerting the inkwell gives him Rush (RILED UP). Worth it when the ink
            // left can't play anything in hand and Rush lets him banish a character now and survive the challenge.
            let Some(u) = info.src.or(info.uid) else { return Pick::Bool(false) };
            let ink = g.ink_available(p);
            if g.pl(p).hand.iter().any(|&x| d(g, x).cost <= ink) {
                return Pick::Bool(false);
            }
            let att = ab::strength(g, u, true);
            let left = ab::willpower(g, u) - g.c(u).damage;
            for t in g.chars(Game::opp(p)) {
                if !g.c(t).exerted {
                    continue;
                }
                if att - ab::resist(g, t) >= ab::willpower(g, t) - g.c(t).damage
                    && ab::strength(g, t, false) - ab::resist(g, u) < left
                {
                    return Pick::Bool(true);
                }
            }
            return Pick::Bool(false);
        }
        dflt.map(from_choice).unwrap_or(Pick::None)
    }

    /// GreedyPolicy._search_decision (roadmap step 8, feature "search_targets"): replay the effect being resolved
    /// on a copy of the game once per candidate answer and keep the answer whose position evaluates best for the
    /// chooser. Candidates are ordered by the polarity prior (harmful effects: the opponent's most valuable cards
    /// first; helpful ones: ours) and only the first 4 are tried. Only single-card picks of a generic effect are
    /// searched (None: fall through to the normal rules); boost targets are left out (searching them matched people
    /// less often: replay check boost first-try 82.4% -> 71.1%).
    fn search_decision(&mut self, g: &Game, p: u8, kind: &'static str, options: &[Choice], info: &AskInfo) -> Option<Uid> {
        const TOP: usize = 4;
        let eff = crate::decision::effect(kind, info);
        if kind == "boost_target" || matches!(eff, Some("boost") | Some("boost_free")) {
            return None;
        }
        let call = g.cur_call.clone()?;
        let pol = crate::decision::polarity(kind, info);
        if crate::decision::tkind(kind) != "target" || info.max.unwrap_or(1) != 1 || !(2..=12).contains(&options.len()) || pol == 0 {
            return None;
        }
        let opts = Self::cards(options);
        if opts.len() != options.len() {
            return None;
        }
        let mine = |u: Uid| g.c(u).owner == p;
        let val = |u: Uid| if card_type(g, u) == CardType::Character { char_value(g, u, 0.0) } else { 1.0 + 0.4 * d(g, u).cost as f64 };
        let good = |u: Uid| if pol < 0 { !mine(u) } else { mine(u) };
        // sorted(options, key=lambda u: (not good(u), -val(u)))[:top]: stable
        let mut keyed: Vec<(bool, f64, Uid)> = opts.iter().map(|&u| (!good(u), -val(u), u)).collect();
        keyed.sort_by(|a, b| a.0.cmp(&b.0).then(a.1.partial_cmp(&b.1).unwrap()));
        let mut best: Option<Uid> = None;
        let mut best_v = -1e18f64;
        for &(_, _, u) in keyed.iter().take(TOP) {
            let mut h = g.clone_with([Box::new(Answer::new(u)), Box::new(Answer::new(u))]);
            let mut ctx = call.ctx.clone();
            let _ = (|| -> crate::Res {
                gn::effect1(&mut h, call.src, call.p, &call.e, &mut ctx)?;
                h.state_check()
            })();
            let v = evaluate(&h, p);
            if v > best_v {
                best = Some(u);
                best_v = v;
            }
        }
        if best.is_some() {
            SEARCHED.with(|c| c.set(c.get() + 1));
        }
        best
    }

    /// GreedyPolicy._may_choice: try the optional effect (and its cost) on a copy; take it if the position is better.
    fn may_choice(&mut self, g: &Game, p: u8, kind: &str, info: &AskInfo) -> bool {
        let effects = info.effects.filter(|e| e.truthy());
        if kind == "may_effect" {
            if let Some(e) = effects {
                if e.at(0).at(0).is_str("bounce") && e.at(0).at(1).get("side").is_str("own") {
                    return !doomed_this_turn(g, p, &g.chars(p)).is_empty();
                }
            }
        }
        let amount = if kind == "may_pay" { info.amount.unwrap_or(0) } else { 0 };
        let blocked = if amount != 0 { blocked_play_value(g, p, amount) } else { 0.0 };
        let src = info.uid;
        let (Some(effects), Some(src)) = (effects, src) else {
            return blocked <= 0.0;
        };
        let nested = self.simulating;
        if nested && (!self.feat.may_rollout || self.in_may) {
            return blocked <= 0.0;
        }
        let trial = |me: &mut Greedy, yes: bool| -> f64 {
            let mut h = me.sim_copy(g, p);
            let prev = me.simulating;
            me.simulating = true;
            let r = (|| -> crate::Res {
                if yes {
                    if amount != 0 {
                        h.pay_ink(p, amount)?;
                    }
                    if kind == "may_discard_for" {
                        let hand = h.pl(p).hand.clone();
                        let opts: Vec<Choice> = hand.iter().map(|&u| Choice::Card(u)).collect();
                        let x = me.choose(&h, p, "discard_own", &opts, &AskInfo::default());
                        let x = ab::py_or_first(x.map(|i| hand[i]), &hand);
                        h.move_to(x, Zone::Discard)?;
                    }
                    let mut ctx = info.ctx.cloned().unwrap_or_default();
                    gn::run_effects(&mut h, src, p, effects, &mut ctx)?;
                }
                h.state_check()
            })();
            let _ = r;
            me.simulating = prev;
            evaluate(&h, p)
        };
        // roadmap step 8, feature "may_rollout": inside a look-ahead copy, try the "may" both ways too (one level
        // deep: a "may" asked inside that trial falls back to the ink rule)
        self.in_may = nested;
        let yes = trial(self, true);
        let no = trial(self, false);
        self.in_may = false;
        yes - blocked >= no
    }

    /// GreedyPolicy._support_for_removal
    fn support_for_removal(&mut self, g: &Game, p: u8, options: &[Uid], amount: i32) -> Option<Uid> {
        if self.simulating_support || amount <= 0 {
            return None;
        }
        let o = Game::opp(p);
        if !g.pl(p).hand.iter().any(|&u| str_removal(d(g, u).id)) {
            return None;
        }
        let mut already = -1e9f64;
        let mut first = true;
        for u in g.chars(o) {
            if ab::strength(g, u, false) >= STRENGTH_REMOVAL_MIN {
                let v = char_value(g, u, 0.0);
                if first || v > already {
                    already = v;
                    first = false;
                }
            }
        }
        let mut cands: Vec<Uid> = options
            .iter()
            .copied()
            .filter(|&u| {
                let s = ab::strength(g, u, false);
                g.c(u).owner == o && s < STRENGTH_REMOVAL_MIN && STRENGTH_REMOVAL_MIN <= s + amount && char_value(g, u, 0.0) > already
            })
            .collect();
        kit::sort_by_f(&mut cands, |u| -char_value(g, u, 0.0));
        for t in cands {
            let mut h = g.clone_with([quick(), quick()]);
            h.cm(t).tmp.add("str", amount);
            if let Some(line) = self.can_banish_this_turn(h, p, t) {
                if !self.simulating {
                    self.support_plan = Some(SupportPlan { turn: g.turn, p, target: t, line: line.into() });
                }
                return Some(t);
            }
        }
        None
    }

    /// GreedyPolicy._can_banish_this_turn (depth 3)
    fn can_banish_this_turn(&self, h: Game, p: u8, t: Uid) -> Option<Vec<Action>> {
        let h = h.clone_with(self.sim_pols(p, true));
        banish_dfs(&h, p, t, 3, self.feat)
    }

    /// GreedyPolicy._follow_support_plan
    pub fn follow_support_plan(&mut self, g: &Game, p: u8, actions: &[Action]) -> Option<Action> {
        let plan = self.support_plan.as_mut()?;
        let t = plan.target;
        if plan.turn != g.turn
            || plan.p != p
            || plan.line.is_empty()
            || g.c(t).zone != Zone::Play
            || ab::strength(g, t, false) < STRENGTH_REMOVAL_MIN
        {
            self.support_plan = None;
            return None;
        }
        let step = plan.line.pop_front().unwrap();
        let nxt = if matches!(step, Action::Ink(_)) {
            let inks: Vec<Action> = actions.iter().filter(|a| matches!(a, Action::Ink(_))).cloned().collect();
            if inks.contains(&step) {
                Some(step)
            } else {
                let idx: Vec<usize> = (0..inks.len()).collect();
                kit::min_by(&idx, |i| d(g, nets::act_card(&inks[i]).unwrap()).cost).map(|i| inks[i].clone())
            }
        } else if actions.contains(&step) {
            Some(step)
        } else {
            None
        };
        if nxt.is_none() {
            self.support_plan = None;
        }
        nxt
    }
}

/// GreedyPolicy._buff_target: who gets a helpful "mods" effect, by what the effect changes: +lore on a character
/// that can still quest this turn, +strength / Challenger on one that can still challenge, +willpower / Resist /
/// Ward on the one the opponent would banish. Anything else: the most valuable ready character, as before.
fn buff_target(g: &Game, p: u8, mine: &[Uid], info: &AskInfo, val: impl Fn(Uid) -> f64) -> Option<Uid> {
    let rd: Vec<Uid> = mine.iter().copied().filter(|&u| !g.c(u).exerted).collect();
    let ready: &[Uid] = if rd.is_empty() { mine } else { &rd };
    let changes = match (info.effect, info.changes) {
        (Some("mods"), Some(c)) => c,
        _ => return kit::max_by(ready, &val),
    };
    let mut keys: Vec<String> = vec![];
    for ch in changes.list() {
        keys.push(if ch.at(0).is_str("mod") { ch.at(1).str().to_string() } else { format!("kw:{}", ch.at(1).str()) });
    }
    let has = |k: &str| keys.iter().any(|x| x == k);
    let our_turn = g.active == p;
    if has("lore") && our_turn {
        let questers: Vec<Uid> =
            ready.iter().copied().filter(|&u| !g.c(u).exerted && g.is_dry(u) && ab::can_quest(g, u)).collect();
        if !questers.is_empty() {
            return kit::max_by(&questers, |u| (ab::lore_value(g, u), val(u)));
        }
    }
    if (has("str") || has("kw:challenger")) && our_turn {
        let att: Vec<Uid> = ready
            .iter()
            .copied()
            .filter(|&u| !g.c(u).exerted && g.can_challenge_now(u) && !d(g, u).cant_challenge && ab::can_challenge(g, u))
            .collect();
        if !att.is_empty() {
            return kit::max_by(&att, &val);
        }
    }
    if has("wp") || has("kw:resist") || has("kw:ward") || has("kw:bodyguard") {
        let danger: Vec<Uid> = mine.iter().copied().filter(|&u| eval::threatened(g, u)).collect();
        if !danger.is_empty() {
            return kit::max_by(&danger, &val);
        }
    }
    kit::max_by(ready, &val)
}

/// GreedyPolicy._choose_by_polarity: a choice no handler knows, answered from the typed decision instead of taking
/// options[0]. Harmful effects go to the opponent's most valuable card (else our least valuable), helpful ones to
/// our most valuable card (else the opponent's least valuable).
fn choose_by_polarity(g: &Game, p: u8, kind: &str, options: &[Choice], info: &AskInfo, val: impl Fn(Uid) -> f64) -> Pick {
    let optional = crate::decision::optional(info);
    let all_cards = options.iter().all(|c| matches!(c, Choice::Card(_)));
    if options.is_empty() || !all_cards {
        return if optional || options.is_empty() { Pick::None } else { from_choice(options[0]) };
    }
    let opts: Vec<Uid> = options.iter().filter_map(|c| if let Choice::Card(u) = c { Some(*u) } else { None }).collect();
    let theirs: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner != p).collect();
    let mine: Vec<Uid> = opts.iter().copied().filter(|&u| g.c(u).owner == p).collect();
    let pol = crate::decision::polarity(kind, info);
    if pol < 0 {
        if !theirs.is_empty() {
            return card_pick(kit::max_by(&theirs, &val));
        }
        return if optional { Pick::None } else { card_pick(kit::min_by(&mine, &val)) };
    }
    if pol > 0 {
        if !mine.is_empty() {
            return card_pick(kit::max_by(&mine, &val));
        }
        return if optional { Pick::None } else { card_pick(kit::min_by(&theirs, &val)) };
    }
    if optional {
        Pick::None
    } else {
        from_choice(options[0])
    }
}

fn from_choice(c: Choice) -> Pick {
    match c {
        Choice::Card(u) => Pick::Card(u),
        Choice::Bool(b) => Pick::Bool(b),
        Choice::Int(i) => Pick::Int(i),
        Choice::Str(x) => Pick::Str(x),
    }
}

/// GreedyPolicy._banish_dfs: the actions (at most depth) that banish t this turn, or None.
fn banish_dfs(h: &Game, p: u8, t: Uid, depth: i32, feat: Feat) -> Option<Vec<Action>> {
    if depth == 0 || h.ended {
        return None;
    }
    let mut acts = vec![];
    let mut inked = false;
    for a in h.legal_actions() {
        match &a {
            Action::Ink(u) => {
                if !inked && !str_removal(d(h, *u).id) {
                    acts.push(a.clone());
                    inked = true;
                }
            }
            Action::Play(u) | Action::Shift(u, ..) | Action::Sing(u, _) => {
                let dd = d(h, *u);
                if str_removal(dd.id) || (dd.is_char() && dd.cost <= 3) {
                    acts.push(a.clone());
                }
            }
            _ => {}
        }
    }
    let sim = Greedy { simulating: true, simulating_support: true, feat, w: super::irtags::w(), ..Default::default() };
    for a in acts {
        let mut k = h.clone_with(sim.sim_pols(p, true));
        if k.do_action(&a).is_err() {
            return None;
        }
        if !k.chars(Game::opp(p)).contains(&t) {
            return Some(vec![a]);
        }
        if let Some(rest) = banish_dfs(&k, p, t, depth - 1, feat) {
            let mut v = vec![a];
            v.extend(rest);
            return Some(v);
        }
    }
    None
}

/// GreedyPolicy._doomed_this_turn
pub fn doomed_this_turn(g: &Game, p: u8, options: &[Uid]) -> Vec<Uid> {
    let o = Game::opp(p);
    if g.active != o {
        return vec![];
    }
    let atts: Vec<Uid> = g
        .chars(o)
        .into_iter()
        .filter(|&a| !g.c(a).exerted && g.can_challenge_now(a) && !d(g, a).cant_challenge && ab::can_challenge(g, a))
        .collect();
    let mut out = vec![];
    for &u in options {
        if g.c(u).owner != p || g.c(u).zone != Zone::Play {
            continue;
        }
        let left = ab::willpower(g, u) - g.c(u).damage;
        if atts.iter().any(|&a| g.challenge_targets(a).contains(&u) && ab::strength(g, a, true) - ab::resist(g, u) >= left) {
            out.push(u);
        }
    }
    out
}

/// GreedyPolicy._blocked_play_value
fn blocked_play_value(g: &Game, p: u8, amount: i32) -> f64 {
    let ink = g.ink_available(p);
    let mut best = 0.0f64;
    for &u in g.pl(p).hand.iter() {
        let dd = d(g, u);
        if dd.song {
            continue;
        }
        let cost = if dd.is_char() { g.char_cost(p, u, dd.cost) } else { g.other_cost(p, u) };
        if ink - amount < cost && cost <= ink {
            let v = char_value_static(dd);
            if v > best {
                best = v;
            }
        }
    }
    best
}

/// ai._sim_pick: the option whose result evaluates best for p (one copy per distinct card)
fn sim_pick(g: &Game, p: u8, options: &[Uid], apply: impl Fn(&mut Game, Uid) -> crate::Res) -> Option<Uid> {
    let mut best = options.first().copied();
    let mut best_v = -1e18f64;
    let mut seen: Vec<&str> = vec![];
    for &u in options {
        let id = d(g, u).id;
        if seen.contains(&id) {
            continue;
        }
        seen.push(id);
        let mut h = g.clone_with([quick_sim(), quick_sim()]);
        let _ = (|| -> crate::Res {
            apply(&mut h, u)?;
            h.state_check()
        })();
        let v = evaluate(&h, p);
        if v > best_v {
            best = Some(u);
            best_v = v;
        }
    }
    best
}

/// ai._best_replayed_song
fn best_replayed_song(g: &Game, p: u8, options: &[Uid]) -> Option<Uid> {
    let base = evaluate(g, p);
    let mut best = None;
    let mut best_v = base + 0.3;
    let mut seen: Vec<&str> = vec![];
    for &u in options {
        let id = d(g, u).id;
        if seen.contains(&id) {
            continue;
        }
        seen.push(id);
        let mut h = g.clone_with([quick_sim(), quick_sim()]);
        let _ = (|| -> crate::Res {
            ab::replay_song_from_discard(&mut h, p, u)?;
            h.state_check()
        })();
        let v = evaluate(&h, p);
        if v > best_v {
            best = Some(u);
            best_v = v;
        }
    }
    best
}

pub fn card_type(g: &Game, u: Uid) -> CardType {
    d(g, u).ctype
}
