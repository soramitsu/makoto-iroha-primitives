#!/usr/bin/env python3
"""Compare chain label acceptance with the Rust Iroha validator in both execution modes."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def consumer(positions, lengths):
    return f"""fn main() -> u8 {{
    let masks: [u8; 256] = {positions};
    let sizes: [u8; 131] = {lengths};
    let mut data = [65u8,0,90];
    let mut i: usize = 0;
    while i < 256
        invariant i <= 256
        decreases 256 - i
    {{
        data[1] = i as u8;
        let single = chain_label::valid(&data, 1, 2);
        let first = chain_label::valid(&data, 1, 3);
        let middle = chain_label::valid(&data, 0, 3);
        let last = chain_label::valid(&data, 0, 2);
        if single != ((masks[i] & 1) != 0) {{ return 1; }}
        if first != ((masks[i] & 2) != 0) {{ return 2; }}
        if middle != ((masks[i] & 4) != 0) {{ return 3; }}
        if last != ((masks[i] & 8) != 0) {{ return 4; }}
        i += 1;
    }}
    let label = [65u8; 130];
    let mut n: usize = 0;
    while n <= 130
        invariant n <= 131
        decreases 131 - n
    {{
        let ok = chain_label::valid(&label, 0, n);
        if ok != (sizes[n] == 1) {{ return 5; }}
        n += 1;
    }}
    0
}}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iroha", type=Path, required=True)
    parser.add_argument("--kamotsu", type=Path, required=True)
    args = parser.parse_args()
    kamotsu = args.kamotsu.resolve()
    with tempfile.TemporaryDirectory(prefix="chain-label-") as tmp:
        root = Path(tmp).resolve()
        # Compile the validator directly. Its only dependency is the Rust standard library.
        shutil.copy(args.iroha / "crates/iroha_primitives/src/chain_id.rs", root)
        shutil.copy(HERE / "reference.rs", root)
        subprocess.run(["rustc", "--edition=2024", "reference.rs"], cwd=root, check=True)
        rows = subprocess.check_output([root / "reference"], text=True).splitlines()
        positions, lengths = map(json.loads, rows)
        package = json.dumps(os.path.relpath(HERE.parent, root), ensure_ascii=False)
        (root / "Kamotsu.toml").write_text(f"""[package]
name = "label_vectors"
version = "0.1.0"
edition = "2027"
[toolchain]
makoto = "0.1.0"
[dependencies]
iroha_primitives = {{ path = {package} }}
""")
        (root / "src").mkdir()
        (root / "src/main.mkt").write_text(consumer(positions, lengths))
        for cmd in ([kamotsu, "run"], [kamotsu, "build"], [root / "target/debug/label_vectors"]):
            subprocess.run(cmd, cwd=root, check=True)
    print("Interpreter and checked native code matched Rust on 1,155 chain label cases.")


if __name__ == "__main__":
    main()
