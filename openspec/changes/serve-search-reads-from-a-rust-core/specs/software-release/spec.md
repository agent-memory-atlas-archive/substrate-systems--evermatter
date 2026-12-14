## ADDED Requirements

### Requirement: The read core ships in an optional companion distribution

The read-core binary SHALL ship in the companion distribution `evermatter-native`, built with maturin as a binary. The main distribution SHALL name it as the extra `evermatter[native]`, and SHALL stay a pure wheel whose sdist needs no Rust toolchain. Companion wheels SHALL cover manylinux and musllinux on x86_64 and aarch64, win_amd64 and macOS arm64.

#### Scenario: A plain install needs no Rust

- **WHEN** someone installs the main distribution, or runs `uv sync` in a checkout, without the extra
- **THEN** no Rust toolchain is needed, and every vault serves on `python`

### Requirement: Every install path handles the companion the same way

The managed install SHALL add the extra only when a published companion wheel matches the platform, and SHALL never build it from source. Every image SHALL install the companion from the release's own wheels. Every shipped install line SHALL be pinned to the release. The pull request tier SHALL build the core and run the engine differential test.

#### Scenario: A platform without a companion wheel

- **WHEN** the managed install runs on a platform that has no companion wheel
- **THEN** it installs the pure distribution, and a vault set to `rust` serves on `python` with the reason `not_installed`

#### Scenario: CI proves the engines agree on every pull request

- **WHEN** a pull request changes the lexical store, the scorer or the embedding index, and nothing under `native/`
- **THEN** the pull request tier still builds the core and runs the engine differential test
