//! Lists the custom ability functions not ported yet: "<card id> <key>" per line.
fn main() {
    for (id, k) in lorcana::generic::missing_fns() {
        println!("{id} {k}");
    }
}
