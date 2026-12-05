//! Emit compact codewords from Iroha's production RS16 encoder for cross-language tests.
use iroha_primitives::erasure::rs16::compact::CompactShape;

// Use CompactShape's actual decoder for the masks and mutations exercised by Makoto.
fn check_recovery(
    shape: CompactShape,
    k: usize,
    original: &[u8],
    payload: &[u8],
    present: &[bool],
    corruption: Option<(usize, usize)>,
) {
    let n = shape.chunk_count() / shape.stripe_count();
    let mut supplied = original.to_vec();
    if let Some((row, offset)) = corruption {
        supplied[shape.chunk_range(row).unwrap().start + offset] ^= 1;
    }
    let rows = present
        .iter()
        .enumerate()
        .map(|(i, retained)| retained.then(|| &supplied[shape.chunk_range(i).unwrap()]))
        .collect::<Vec<_>>();
    let mut recovered = vec![239; original.len()];
    let mut body = vec![239; payload.len()];
    let mut work = vec![0; shape.workspace_words()];
    let ok = shape
        .reconstruct_into(&rows, &mut body, &mut recovered, &mut work, |_, _| true)
        .is_ok();
    assert_eq!(
        ok,
        corruption.is_none()
            && present
                .chunks_exact(n)
                .all(|stripe| stripe.iter().filter(|v| **v).count() >= k)
    );
    if ok {
        assert_eq!(recovered, original);
        assert_eq!(body, payload);
    }
}

fn recovery_checks() {
    for (len, k, m, width) in [
        (1, 1, 1, 4),
        (13, 2, 2, 4),
        (39, 3, 2, 6),
        (61, 4, 3, 8),
        (99, 16, 16, 4),
    ] {
        let shape = CompactShape::new(len, k, m, width).unwrap();
        let payload = (0..len).map(|i| (19 + i * 73) as u8).collect::<Vec<_>>();
        let mut full = vec![0; shape.encoded_bytes()];
        shape
            .encode_into(&payload, &mut full, &mut vec![0; shape.workspace_words()])
            .unwrap();
        let n = k + m;
        let masks = if n == 32 {
            vec![
                0, 0x7fff, 0xfffe0000, 0xffff, 0xffff0000, 0x80007fff, 0xaaaaaaaa, 0x55555555,
                0x0f0f0f0f, 0xffffffff,
            ]
        } else {
            (0..(1u32 << n)).collect()
        };
        for mask in masks {
            let present = (0..shape.chunk_count())
                .map(|i| mask & (1u32 << ((i % n + i / n) % n)) != 0)
                .collect::<Vec<_>>();
            check_recovery(shape, k, &full, &payload, &present, None);
            if mask.count_ones() as usize > k {
                for (stripe, flags) in present.chunks_exact(n).enumerate() {
                    let last = flags.iter().rposition(|v| *v).unwrap();
                    check_recovery(
                        shape,
                        k,
                        &full,
                        &payload,
                        &present,
                        Some((stripe * n + last, 0)),
                    );
                }
            }
        }
    }
    for width in [2, 8190, 8192, 8194, 262144] {
        let shape = CompactShape::new(4 * width, 4, 2, width).unwrap();
        // Each window is the prefix of its row in the 256 KiB codeword.
        let payload = (0..4 * width)
            .map(|i| {
                let full = i / width * 262144 + i % width;
                (19 + full * 73 + full / 4093) as u8
            })
            .collect::<Vec<_>>();
        let mut word = vec![0; shape.encoded_bytes()];
        shape
            .encode_into(&payload, &mut word, &mut vec![0; shape.workspace_words()])
            .unwrap();
        for mask in 0..64 {
            let flags = (0..6).map(|r| mask & (1 << r) != 0).collect::<Vec<_>>();
            check_recovery(shape, 4, &word, &payload, &flags, None);
            for (row, _) in flags.iter().enumerate().filter(|(_, v)| **v).skip(4) {
                for edge in [0, width - 1] {
                    check_recovery(shape, 4, &word, &payload, &flags, Some((row, edge)));
                }
            }
        }
    }
    let width = 8192;
    let shape = CompactShape::new(8 * width, 4, 2, width).unwrap();
    let payload = (0..8 * width)
        .map(|i| (19 + i * 73 + i / 4093) as u8)
        .collect::<Vec<_>>();
    let mut word = vec![0; shape.encoded_bytes()];
    shape
        .encode_into(&payload, &mut word, &mut vec![0; shape.workspace_words()])
        .unwrap();
    for selection in 0..65 {
        let flags = (0..12)
            .map(|row| {
                let mask = if selection == 64 {
                    if row < 6 { 15 } else { 51 }
                } else {
                    selection
                };
                mask & (1 << (row % 6)) != 0
            })
            .collect::<Vec<_>>();
        check_recovery(shape, 4, &word, &payload, &flags, None);
    }
}

fn main() {
    let mode = std::env::args().nth(1);
    if mode.as_deref() == Some("--recovery-checks") {
        recovery_checks();
        println!("ok");
        return;
    }
    if mode.as_deref() == Some("--buffer-checks") {
        let shape = CompactShape::new(3, 2, 1, 4).unwrap();
        let source = [10u8, 11, 12];
        let mut word = [99u8; 6];
        let mut scratch = [0u16; 8];
        assert!(
            shape
                .encode_into(&source, &mut word, &mut scratch[..7])
                .is_err()
        );
        assert!(
            shape
                .encode_into(&source[..2], &mut word, &mut scratch)
                .is_err()
        );
        assert!(
            shape
                .encode_into(&source, &mut [0u8; 7], &mut scratch)
                .is_err()
        );
        assert_eq!(word, [99u8; 6]);
        for m in [2, 3] {
            let shape = CompactShape::new(16, 4, m, 4).unwrap();
            let count = 4 * (m + 3);
            assert_eq!(shape.workspace_words(), count);
            let mut work = vec![0u16; count];
            let mut word = vec![99u8; shape.encoded_bytes()];
            assert!(
                shape
                    .encode_into(&[3; 16], &mut word, &mut work[..count - 1])
                    .is_err()
            );
            assert!(word.iter().all(|byte| *byte == 99));
            shape.encode_into(&[3; 16], &mut word, &mut work).unwrap();
        }
        assert!(CompactShape::new(16, 4, 0, 4).is_err());
        println!("ok");
        return;
    }
    if matches!(mode.as_deref(), Some("--wide-four-two" | "--two-stripes")) {
        use std::io::Write;
        let (stripes, width) = if mode.as_deref() == Some("--two-stripes") {
            (2, 8192)
        } else {
            (1, 262_144)
        };
        let shape = CompactShape::new(stripes * 4 * width, 4, 2, width).unwrap();
        let payload = (0..stripes * 4 * width)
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
