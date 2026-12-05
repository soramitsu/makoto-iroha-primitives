# Iroha chain labels and compact RS16 erasure coding

The [chain_label](src/chain_label.spec.mkt) module ports the shared
`iroha_primitives::chain_id::validate_chain_id` grammar to Makoto.

`chain_label::valid(&bytes, start, end)` checks the half-open byte range
`start..end`. A label contains 1 to 128 ASCII bytes. Its first and last bytes
must be letters or digits. Interior bytes may also include `.`, `_`, `:` and
`-`. Case is significant. The function rejects invalid ranges and leaves
the input untouched.

Use the original bytes when comparing identities. For the compact Norito
`ChainId` record, see the separate
[model library](https://github.com/soramitsu/makoto-iroha-model-base).


## Asset quantities

The [quantity module](src/quantity.spec.mkt) implements the canonical nonnegative
Iroha decimal domain. The little-endian mantissa spans 0 through 2^511−1 and the
scale spans 0 through 28. Checked addition and subtraction retain the full aligned
intermediate before removing fractional trailing zeroes and enforcing the final
bound. The unsigned magnitude kernels come from the [num_bigint package](https://github.com/soramitsu/makoto-num-bigint). The module writes complete bare Norito quantities with their signed mantissa and scale. It also reads signed Norito mantissa spans and canonical quantity
text and writes the same decimal text as Rust.

Use `checked_mul_count` to multiply a decimal fee rate by a u64 meter count and `at_most` to compare two canonical quantities with different scales. The differential test compares 1,040 additions, subtractions, multiplications and order comparisons against Rust, including fractional precision, carries, cancellation, overflow and underflow. From a Rust
Iroha checkout with a warm `iroha_primitives` build, use the matching rlib and
the library checkout in `PRIMITIVES`.

```sh
rustc --edition 2024 "$PRIMITIVES/conformance/quantity_reference.rs" \
    --extern iroha_primitives="$RUST_PRIMITIVES_RLIB" \
    -L "dependency=$(dirname "$RUST_PRIMITIVES_RLIB")" -o /tmp/quantity-reference
python3 "$PRIMITIVES/conformance/quantity_compare.py" \
    --kamotsu "$KAMOTSU" --reference /tmp/quantity-reference
```

## Nominal numeric frames

`numeric_frame::valid(kind, data, start, end)` validates the original fixed-layout Norito V1 frame for IntValueV1, DecimalValueV1 or QuantityValueV1. It checks the 16-byte type schema, layout, checksum, length, minimal signed two’s-complement mantissa, and the scaled decimal or nonnegative quantity domain. The largest accepted frame occupies 109 bytes.

## Compact RS16 codes

The [RS16 module](src/rs16.spec.mkt) implements Iroha's exact compact stripe
geometry, produces the complete codeword from a payload and reconstructs every
systematic and parity row from any k distinct rows per stripe. Symbols are little-endian GF(2^16) elements with primitive
polynomial 0x1100b. Evaluation points are successive powers of 2. The scalar
implementation evaluates systematic Vandermonde interpolation in caller-owned
buffers. It compares extra received rows, checks the last stripe's zero padding
and copies the original payload in systematic order.

Use `shape` to validate geometry and `chunk_range` to locate each row in the
ordered codeword. For encoding, pass the exact payload and codeword lengths
and at least k*(m+3) scratch words to `encode`. For recovery, set one presence
byte for each independently authenticated row. `reconstruct` needs at least 4*k u16 workspace words. Treat outputs as
scratch until reconstruction succeeds and every row commitment matches the
signed manifest. A supplied honest row set authenticates neither its sender
nor the certificate by itself.

To verify a complete codeword from storage, prepare its coefficient table once
with `systematic(k, m)`. Pass equal even-width column windows from all k+m
rows of one stripe to `check_columns` in systematic-then-parity order.
For a partial codeword, use `recovery(k, m, available)` separately for each
stripe. Bit zero is its first systematic row. Pass the resulting plan and
a mutable equal-width column window to `recover_columns`. The function
interpolates missing columns and checks every additional received column
against the same basis. Authenticate the resulting rows against their
individual signed commitments. Both streaming kernels use memory independent
of the payload length. On 4+2 windows at least 8 KiB wide, recovery combines
both targets into a 32-bit lookup result. Eight 256-entry byte tables require
8 KiB of temporary storage and work with any four selected row indices.

Run `python3 conformance/rs16_compare.py --kamotsu /path/to/kamotsu` to compare
all 180 received-row masks across four codewords emitted by the Rust encoder,
plus ten selected masks at the full sixteen-data, sixteen-parity limit.
The [Rust fixture producer](conformance/rs16_reference.rs) uses
`iroha_primitives::erasure::rs16::compact::CompactShape`. Passing its compiled
binary as `--reference` checks the pinned codewords and tests all 64 row masks
on a fresh 4+2 Rust codeword with 256 KiB rows, including corrupt surplus originals.

The Arm64 compiler patch recognizes the checked 4+2 table operations. It uses
NEON lookup instructions and can process disjoint whole stripes concurrently
when they share four source coordinates. The Makoto fallback uses the same field
products and byte order.

## Compare with Rust

From this directory, supply a Rust Iroha checkout and a Kamotsu binary.

```sh
kamotsu test --native
python3 conformance/compare.py --iroha /path/to/iroha --kamotsu "$(command -v kamotsu)"
```

The comparison uses `rustc` to compile the checkout's chain label validator
directly. It checks every byte as a single label and in the first, middle and
last positions, then checks lengths 0 through 130. Both the interpreter and a
checked native executable must agree with Rust on all 1,155 cases.

## Use with Kamotsu

This [Makoto](https://github.com/soramitsu/makoto) source library uses the package name `iroha_primitives`. With a matching Kamotsu toolchain on your path, run these commands from a directory for sibling checkouts.

```sh
git clone https://github.com/soramitsu/makoto-iroha-primitives.git iroha_primitives
git clone https://github.com/soramitsu/makoto-num-bigint.git num_bigint
kamotsu --package iroha_primitives check
kamotsu --package iroha_primitives test
```

A sibling application can import the package from its `Kamotsu.toml`.

```toml
[dependencies]
iroha_primitives = { path = "../iroha_primitives" }
```

## License

[Apache License 2.0](LICENSE).

## Integer frames

`numeric_frame::int_word` interprets a scalar register as a signed or unsigned 64-bit word. `int_word_frame_len` and `write_int_word` size and write the exact typed Norito `IntValueV1` frame. They enforce Iroha’s empty-mantissa encoding for zero and preserve unsigned values through `u64::MAX`.
