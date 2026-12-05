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
    masks = (range(2**n) if n < 32 else
             (0, 0x00007fff, 0xfffe0000, 0x0000ffff, 0xffff0000,
              0x80007fff, 0xaaaaaaaa, 0x55555555, 0x0f0f0f0f, 0xffffffff))
    samples = ", ".join(f"{value}u32" for value in masks)
    data = ", ".join(f"{b}u8" for b in word)
    return f"""fn case_{i}() -> bool {{
    let s=match rs16::shape({length},{k},{m},{row}){{Some(v)=>v,None=>{{return false;}}}};
    let full=[{data}];
    if s.encoded!=full.len() || s.chunks!={stripes*n} {{return false;}}
    let mut source=[0u8;{length}];
    let mut pos:usize=0;
    while pos<{length} decreases {length}-pos {{
        source[pos]=((19+pos*73)%256) as u8;
        pos+=1;
    }}
    let mut encoded=[255u8;{len(word)}];
    let mut scratch=[0u16;{k*(m+3)}];
    let encoded_ok=rs16::encode(&s,&source,&mut encoded,&mut scratch);
    if !encoded_ok || encoded!=full {{return false;}}
    let masks=[{samples}];
    let mut selection: usize=0;
    while selection<masks.len() decreases masks.len()-selection {{
        let mask=masks[selection];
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
        let mut stripe: usize=0;
        while stripe<s.stripes decreases s.stripes-stripe {{
            let first=match rs16::chunk_range(&s,stripe*{n}) {{Some(v)=>v,None=>{{return false;}}}};
            let width=first.end-first.start;
            let mut columns=[0u8;{n*row}];
            let mut basis=0u32;
            let mut last: usize=0;
            let mut r: usize=0;
            while r<{n} decreases {n}-r {{
                if flags[stripe*{n}+r]!=0 {{
                    basis|=1u32<<(r as u32);
                    last=r;
                }}
                let mut j: usize=0;
                while j<width decreases width-j {{
                    columns[r*width+j]=word[first.start+r*width+j];
                    j+=1;
                }}
                r+=1;
            }}
            match rs16::recovery({k},{m},basis) {{
                Some(plan)=>{{
                    if count<{k} {{return false;}}
                    let recovered=rs16::recover_columns(&plan,&mut columns,width);
                    if !recovered {{return false;}}
                    let mut j: usize=0;
                    while j<{n}*width decreases {n}*width-j {{
                        if columns[j]!=full[first.start+j] {{return false;}}
                        j+=1;
                    }}
                    if count>{k} {{
                        columns[last*width]^=1;
                        let inconsistent=rs16::recover_columns(&plan,&mut columns,width);
                        if inconsistent {{return false;}}
                    }}
                }},
                None=>{{if count>={k} {{return false;}}}}
            }}
            stripe+=1;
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
        selection+=1;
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
    if args.reference and subprocess.check_output([args.reference.resolve(), "--buffer-checks"]) != b"ok\n":
        raise ValueError("Rust buffer rejections differ from encoder_rejects_geometry_and_buffer_mismatch")
    if args.reference and subprocess.check_output([args.reference.resolve(), "--recovery-checks"]) != b"ok\n":
        raise ValueError("Rust decoder differs on recovery masks or surplus-row corruption")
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
        if args.reference:
            # Run every 4+2 selection at the maximum row width on a fresh Rust
            # codeword. Each surplus row is corrupted at both ends in turn.
            with (pkg / "Kamotsu.toml").open("a") as manifest:
                manifest.write("\n[capabilities]\nio = true\n")
            shutil.copyfile(HERE / "rs16_wide.mkt", pkg / "src/main.mkt")
            subprocess.run([compiler, "build"], cwd=pkg, check=True)
            wide = subprocess.check_output([args.reference.resolve(), "--wide-four-two"])
            if len(wide) != 6 * 262144:
                raise ValueError("Rust oracle emitted an unexpected 4+2 codeword length")
            subprocess.run([pkg / "target/debug/rs16_vectors"], input=wide, check=True)
            shutil.copyfile(HERE / "rs16_batch.mkt", pkg / "src/main.mkt")
            subprocess.run([compiler, "build"], cwd=pkg, check=True)
            batch = subprocess.check_output([args.reference.resolve(), "--two-stripes"])
            subprocess.run([pkg / "target/debug/rs16_vectors"], input=batch, check=True)
            print("Verified whole-codeword encode and 66 two-stripe reconstruction selections.")
            print("Verified all 64 4+2 masks at five window widths through 256 KiB, including corrupt surplus originals.")
    print("Verified both decoders for every mask on four Rust codewords and ten 16+16 selections, including cross-stripe bases, pure parity, bit 31, insufficient rows and corrupt extra originals.")


if __name__ == "__main__":
    main()
