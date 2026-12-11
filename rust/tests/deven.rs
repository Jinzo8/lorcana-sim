//! DEVEN's card-text features in Rust (bot/irtags.rs, greedy.rs search_decision / may_rollout): the IR tag values
//! match lorcana/ai.py, and a DEVEN game really searches its effect choices. Move-by-move parity with Python is
//! checked by rust/parity/ci.sh (bot parity, "mooo-deven").

use lorcana::bot::greedy::searched_choices;
use lorcana::bot::human::{bot_config, HumanPolicy};
use lorcana::bot::irtags;
use lorcana::cards::deck;
use lorcana::Game;

#[test]
fn ability_and_keep_values() {
    // tests/test_ability_value.py
    assert!(irtags::tag_keep_value("9-97") > 0.0); // Under the Sea
    assert_eq!(irtags::tag_keep_value("9-13"), 0.0);
    // 1-10 has Bodyguard and Support: 0.3 + 0.3
    assert_eq!(irtags::ability_value("1-10"), 0.3 * 1.0 + 0.3 * 1.0);
    assert_eq!(irtags::card_tags("1-10")[irtags::TAGS.iter().position(|t| *t == "bodyguard").unwrap()], 1.0);
}

#[test]
fn weights_are_scoped() {
    let aw = irtags::AbilW { c_abil: 0.25, tag_keep: 1.0 };
    assert_eq!(irtags::w(), irtags::AbilW::default());
    irtags::with_w(aw, || assert_eq!(irtags::w(), aw));
    assert_eq!(irtags::w(), irtags::AbilW::default());
}

#[test]
fn deven_searches_effect_choices() {
    let before = searched_choices();
    let a = deck("amber-amethyst-glasgow").unwrap();
    let b = deck("amethyst-ruby").unwrap();
    for s in 1..5u64 {
        let pols: [Box<dyn lorcana::policy::Policy>; 2] = [
            Box::new(HumanPolicy::new(bot_config("mooo-deven-v4").unwrap(), s * 1000 + 1)),
            Box::new(HumanPolicy::new(bot_config("mooo-deven-v4").unwrap(), s * 1000 + 2)),
        ];
        let mut g = Game::new([&a, &b], pols, s, Some((s % 2) as u8));
        assert!(g.track_calls);
        g.play_game();
    }
    // the same 4 games in Python (rust/parity/py_bots.py mooo-deven mooo-deven ... 1 4) answer 18 choices this way
    assert_eq!(searched_choices() - before, 18);
}

#[test]
fn deven_under_the_search() {
    // the roster's "deven": MOOO's instincts under the search, with DEVEN's features in the bot it wraps (here with a
    // tiny search so the test is quick)
    let spec = lorcana::bot::roster::resolve("deven+search:sims=2,depth=1,cands=2").unwrap();
    assert!(spec.cfg.search_targets && spec.cfg.may_rollout && spec.cfg.c_abil == 0.25 && spec.cfg.tag_keep == 1.0);
    let before = searched_choices();
    let a = deck("amber-amethyst-glasgow").unwrap();
    let b = deck("amethyst-ruby").unwrap();
    for s in 1..3u64 {
        let pols = [lorcana::bot::roster::build_spec(&spec, s), lorcana::bot::roster::build("mooo", s + 7).unwrap()];
        let mut g = Game::new([&a, &b], pols, s, Some(0));
        assert!(g.track_calls);
        g.play_game();
    }
    assert!(searched_choices() > before);
}
