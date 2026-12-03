"""Reconstruct pinned Rust systematic codewords with every recoverable row subset."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def native_case(i, line):
    length, k, m, row, codeword = line.split()
    length, k, m, row = map(int, (length, k, m, row))
    word = bytes.fromhex(codeword)
    n = k + m
    stripes = (length-1)//(k*row)+1
    data = ", ".join(f"{b}u8" for b in word)
    return f"""fn case_{i}() -> bool {{
    let s=match rs16::shape({length},{k},{m},{row}){{Some(v)=>v,None=>{{return false;}}}};
    let full=[{data}];
    if s.encoded!=full.len() || s.chunks!={stripes*n} {{return false;}}
    let mut mask=0u32;
    while mask<{2**n} decreases {2**n}-mask {{
        let mut word=full;
        let mut flags=[0u8;{stripes*n}];
        let mut count: usize=0;
        let mut chunk: usize=0;
        while chunk<flags.len() decreases flags.len()-chunk {{
            // Rotate each stripe's mask to exercise distinct interpolation bases.
            let bit=((chunk%{n})+(chunk/{n}))%{n};
            let available=((mask>>(bit as u32))&1)!=0;
            if available {{
                flags[chunk]=1;
                if chunk<{n} {{count+=1;}}
            }} else {{
                let span=match rs16::chunk_range(&s,chunk) {{Some(v)=>v,None=>{{return false;}}}};
                let mut j=span.start;
                while j<span.end decreases span.end-j {{word[j]=239; j+=1;}}
            }}
            chunk+=1;
        }}
        let mut scratch=[0u16;{4*k}];
        let mut payload=[0u8;{length}];
        let ok=rs16::reconstruct(&s,&mut word,&flags,&mut payload,&mut scratch);
        if ok!=(count>={k}) {{return false;}}
        if ok {{
            if word!=full {{return false;}}
            let mut j: usize=0;
            while j<payload.len() decreases payload.len()-j {{
                if payload[j]!=((19+j*73)%256) as u8 {{return false;}}
                j+=1;
            }}
        }}
        mask+=1;
    }}
    true
}}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", default="kamotsu")
    parser.add_argument("--reference", type=Path, help="compiled rs16_reference.rs")
    args = parser.parse_args()
    compiler = Path(shutil.which(args.kamotsu)).resolve()
    pinned = (HERE / "rs16_vectors.txt").read_bytes()
    if args.reference and subprocess.check_output([args.reference.resolve()]) != pinned:
        raise ValueError("Rust encoder differs from pinned codewords")
    rows = pinned.decode("ascii").splitlines()
    with tempfile.TemporaryDirectory(prefix="makoto-rs16-") as tmp:
        pkg = Path(tmp).resolve()
        (pkg/"src").mkdir()
        lib = json.dumps(os.path.relpath(HERE.parent,pkg))
        (pkg/"Kamotsu.toml").write_text(
            '[package]\nname = "rs16_vectors"\nversion = "0.1.0"\nedition = "2027"\n'
            '[toolchain]\nmakoto = "0.1.0"\n[dependencies]\n'
            f'iroha_primitives = {{ path = {lib} }}\n'
        )
        checks = "\n".join(f"if !case_{i}() {{return {i+1};}}" for i in range(len(rows)))
        program = "\n".join(native_case(i, line) for i,line in enumerate(rows))
        (pkg/"src/main.mkt").write_text(program + "\nfn main()->u8 {\n"+checks+"\n0\n}\n")
        subprocess.run([compiler,"build"],cwd=pkg,check=True)
        subprocess.run([pkg/"target/debug/rs16_vectors"],check=True)
    print("Verified all 180 row selections against four Rust codewords.")


if __name__ == "__main__":
    main()
