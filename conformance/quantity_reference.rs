//! Evaluate canonical amount inputs with Iroha's exact decimal arithmetic.
use iroha_primitives::numeric::{Numeric, Quantity};
use std::io::{self, BufRead as _};

fn main() {
    for line in io::stdin().lock().lines() {
        let line = line.expect("amount pair");
        let mut fields = line.split_whitespace();
        let left = fields.next().unwrap();
        let right = fields.next().unwrap();
        let count: u64 = fields.next().unwrap().parse().unwrap();
        assert!(fields.next().is_none());
        let a: Quantity = left.parse().expect("Rust accepts left quantity");
        let b: Quantity = right.parse().expect("Rust accepts right quantity");
        assert_eq!(left, a.to_string());
        assert_eq!(right, b.to_string());
        let print = |value: Result<Quantity, _>| {
            value.map_or_else(|_| String::from("-"), |qty| qty.to_string())
        };
        println!("{} {} {} {}", print(a.checked_add(&b)), print(a.checked_sub(&b)),
                 print(a.try_mul_decimal(&Numeric::from(count))), u8::from(a <= b));
    }
}
