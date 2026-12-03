//! Produce acceptance masks with the Iroha checkout's exact chain-label validator.

mod chain_id;

fn accepted(bytes: &[u8]) -> u8 {
    u8::from(std::str::from_utf8(bytes).is_ok_and(|s| chain_id::validate_chain_id(s).is_ok()))
}

fn main() {
    let positions: Vec<u8> = (0..=255)
        .map(|b| {
            accepted(&[b])
                | (accepted(&[b, b'Z']) << 1)
                | (accepted(&[b'A', b, b'Z']) << 2)
                | (accepted(&[b'A', b]) << 3)
        })
        .collect();
    let lengths: Vec<u8> = (0..=130).map(|n| accepted(&[b'A'; 130][..n])).collect();
    println!("{positions:?}");
    println!("{lengths:?}");
}
