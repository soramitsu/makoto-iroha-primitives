//! Evaluate canonical amount inputs with Iroha's exact decimal arithmetic.
use iroha_primitives::numeric::Quantity;
use std::io::{self, BufRead as _};

fn main() {
    for line in io::stdin().lock().lines() {
        let line = line.expect("amount pair");
        let (left, right) = line.split_once(' ').expect("two amounts");
        let a: Quantity = left.parse().expect("Rust accepts left quantity");
        let b: Quantity = right.parse().expect("Rust accepts right quantity");
        assert_eq!(left, a.to_string());
        assert_eq!(right, b.to_string());
        let print = |value: Result<Quantity, _>| {
            value.map_or_else(|_| String::from("-"), |qty| qty.to_string())
        };
        println!("{} {}", print(a.checked_add(&b)), print(a.checked_sub(&b)));
    }
}
