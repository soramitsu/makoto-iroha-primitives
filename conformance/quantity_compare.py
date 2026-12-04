"""Compare checked-native Quantity arithmetic and decimal text with Rust Iroha."""

import argparse
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile

LIBRARY = Path(__file__).resolve().parents[1]
MAX = (1 << 511) - 1


def decimal(magnitude, scale):
    """Spell a positive test operand, keeping its exact canonical value."""
    if magnitude == 0:
        return "0"
    while scale and magnitude % 10 == 0:
        magnitude //= 10
        scale -= 1
    digits = str(magnitude).zfill(scale + 1)
    return digits if not scale else digits[:-scale] + "." + digits[-scale:]


def cases():
    fixed = ["0", "1", "0.1", "0.5", decimal(1, 28), decimal(MAX, 0),
             decimal(MAX, 1), decimal(MAX, 28), decimal(1 << 255, 4), "0.3"]
    pairs = [(a, b) for a in fixed for b in fixed]
    rng = random.Random(20261203)
    for _ in range(160):
        bits = rng.choice([8, 32, 64, 128, 256, 510, 511])
        a = rng.getrandbits(bits)
        b = rng.getrandbits(bits)
        scale = rng.randrange(29)
        pairs.append((decimal(a, scale), decimal(b, rng.choice([scale, rng.randrange(29)]))))
    return pairs


DRIVER = """use quantity::Quantity;

fn token(out: &mut [u8]) -> Option<usize> uses io {
    let length = match read_byte() { Some(n) => n as usize, None => { return None; } };
    if length > out.len() { return None; }
    let mut i: usize = 0;
    while i < length decreases length - i {
        out[i] = match read_byte() { Some(b) => b, None => { return None; } };
        i += 1;
    }
    Some(length)
}

fn operand() -> Option<Quantity> uses io {
    let mut text = [0u8; 155];
    let size = token(&mut text);
    let n = match size { Some(n) => n, None => { return None; } };
    quantity::parse_decimal(&text, 0, n)
}

fn expected(q: Option<Quantity>) -> bool uses io {
    let mut reference = [0u8; 155];
    let size = token(&mut reference);
    let n = match size { Some(n) => n, None => { return false; } };
    let value = match q { Some(x) => x, None => { return n == 1 && reference[0] == 45; } };
    let mut text = [0u8; 155];
    let size = quantity::write_decimal(value, &mut text);
    size == Some(n) && text == reference
}

fn main() -> u8 uses io {
    let mut i: usize = 0;
    while i < CASES decreases CASES - i {
        let a = match operand() { Some(q) => q, None => { return 1; } };
        let b = match operand() { Some(q) => q, None => { return 2; } };
        let add = quantity::checked_add(a, b);
        let sub = quantity::checked_sub(a, b);
        let sum_ok = expected(add);
        let sub_ok = expected(sub);
        let mut count: u64 = 0;
        let mut j: usize = 0;
        while j < 8 decreases 8 - j {
            let byte = match read_byte() { Some(v) => v, None => { return 3; } };
            count |= (byte as u64) << ((j * 8) as u32);
            j += 1;
        }
        let scaled = quantity::checked_mul_count(a, count);
        let product_ok = expected(scaled);
        let order = read_byte();
        let expected_order = if quantity::at_most(a, b) { Some(1u8) } else { Some(0u8) };
        if !sum_ok || !sub_ok || !product_ok || order != expected_order { print_uint(i as u64); println(); return 3; }
        i += 1;
    }
    0
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True,
                        help="quantity_reference.rs linked with the Rust iroha_primitives crate")
    args = parser.parse_args()
    pairs = cases()
    rng = random.Random(8032)
    edges = [0, 1, 2, 10, 2**32, 2**64 - 1]
    counts = [edges[i % len(edges)] if i % 3 else rng.getrandbits(64) for i in range(len(pairs))]
    data = "".join(f"{a} {b} {n}\n" for (a, b), n in zip(pairs, counts, strict=True))
    results = subprocess.check_output([args.reference.resolve()], input=data, text=True).splitlines()
    stream = bytearray()
    for (a, b), result, count in zip(pairs, results, counts, strict=True):
        add, sub, product, order = result.split()
        for token in (a, b, add, sub):
            stream.append(len(token))
            stream.extend(token.encode("ascii"))
        stream.extend(count.to_bytes(8, "little"))
        stream.append(len(product))
        stream.extend(product.encode("ascii"))
        stream.append(int(order))
    with tempfile.TemporaryDirectory(prefix="makoto-quantities-") as tmp:
        root = Path(tmp).resolve()
        (root / "src").mkdir()
        (root / "Kamotsu.toml").write_text(
            '[package]\nname = "quantity_compare"\nversion = "0.1.0"\nedition = "2027"\n'
            '[toolchain]\nmakoto = "0.1.0"\n[capabilities]\nio = true\n[dependencies]\n'
            f'iroha_primitives = {{ path = {json.dumps(os.path.relpath(LIBRARY, root))} }}\n'
        )
        (root / "src/main.mkt").write_text(DRIVER.replace("CASES", str(len(pairs))))
        subprocess.run([args.kamotsu.resolve(), "build"], cwd=root, check=True)
        subprocess.run([root / "target/debug/quantity_compare"], input=stream, check=True)
    print(f"Checked-native Makoto and Rust agree on {4 * len(pairs)} Quantity results.")


if __name__ == "__main__":
    main()
