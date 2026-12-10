//! CPython set iteration order and str-seeded Random, which matchup.adjust relies on for parity.
use lorcana::bot::matchup::py_set_order;
use lorcana::rng::PyRandom;

#[test]
fn set_order_matches_cpython() {
    // list(set(items)) in CPython 3.13
    assert_eq!(py_set_order(&[5, 13, 21, 2]), vec![2, 13, 21, 5]);
    assert_eq!(py_set_order(&[3, 11, 19, 27, 35]), vec![3, 35, 11, 19, 27]);
    assert_eq!(py_set_order(&[100, 4, 68, 36, 7, 1]), vec![1, 100, 4, 36, 7, 68]);
    assert_eq!(py_set_order(&[64, 0, 32, 96, 16, 48, 80]), vec![64, 0, 32, 96, 16, 48, 80]);
}

#[test]
fn str_seed_matches_cpython() {
    assert_eq!(PyRandom::from_str("0:['1-2', '3-4']").random(), 0.7295500669419234);
    assert_eq!(PyRandom::from_str("1:[]").random(), 0.8340265355548698);
}
