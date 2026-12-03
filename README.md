# Iroha chain labels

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
This package currently covers the chain label grammar only.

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
