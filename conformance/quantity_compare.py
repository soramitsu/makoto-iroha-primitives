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
        if !sum_ok || !sub_ok { print_uint(i as u64); println(); return 3; }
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
    data = "".join(f"{a} {b}\n" for a, b in pairs)
    results = subprocess.check_output([args.reference.resolve()], input=data, text=True).splitlines()
    stream = bytearray()
    for (a, b), result in zip(pairs, results, strict=True):
        add, sub = result.split()
        for token in (a, b, add, sub):
            stream.append(len(token))
            stream.extend(token.encode("ascii"))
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
    print(f"Checked-native Makoto and Rust agree on {2 * len(pairs)} Quantity results.")


if __name__ == "__main__":
    main()
