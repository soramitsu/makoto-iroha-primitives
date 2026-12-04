//! Emit compact codewords from Iroha's production RS16 encoder for cross-language tests.
use iroha_primitives::erasure::rs16::compact::CompactShape;

fn main() {
    if std::env::args().nth(1).as_deref() == Some("--wide-four-two") {
        use std::io::Write;
        let width = 262_144;
        let shape = CompactShape::new(4 * width, 4, 2, width).unwrap();
        let payload = (0..4 * width)
            .map(|i| ((19 + i * 73 + i / 4093) % 256) as u8)
            .collect::<Vec<_>>();
        let mut word = vec![0; shape.encoded_bytes()];
        let mut scratch = vec![0; shape.workspace_words()];
        shape
            .encode_into(&payload, &mut word, &mut scratch)
            .unwrap();
        std::io::stdout().lock().write_all(&word).unwrap();
        return;
    }
    for (len, k, m, row) in [
        (1, 1, 1, 4),
        (13, 2, 2, 4),
        (39, 3, 2, 6),
        (61, 4, 3, 8),
        (99, 16, 16, 4),
    ] {
        let shape = CompactShape::new(len, k, m, row).unwrap();
        let payload: Vec<_> = (0..len).map(|i| ((19 + i * 73) % 256) as u8).collect();
        let mut word = vec![0u8; shape.encoded_bytes()];
        let mut scratch = vec![0u16; shape.workspace_words()];
        shape
            .encode_into(&payload, &mut word, &mut scratch)
            .unwrap();
        let hex: String = word.iter().map(|b| format!("{b:02x}")).collect();
        println!("{len} {k} {m} {row} {hex}");
    }
}
