## 1. Contract

- [ ] 1.1 Write `native/read-core/protocol.json` with every operation, header field and block of D1–D6. Add the drift test that loads it from both bindings.
- [ ] 1.2 Add the per-vault `read_engine` setting (D10), memoised by the config file's signature, and the `EVERMATTER_READ_ENGINE` test override.

## 2. The core (Rust)

- [ ] 2.1 Create the crate `native/read-core/`: the frame reader and writer, the handshake, the ping, and the two request queues on one bounded pool (D1, D7, D8).
- [ ] 2.2 Build the lexical index: per-path versions, boundaries, overlays, retention and `unavailable` replies (D3). Add candidate selection, frequencies, Okapi parity with `rank_bm25` 0.2.2 and carry statistics (D4).
- [ ] 2.3 Build the vector, unit and CLIP indexes: token-checked patches, side builds with an atomic swap, masks, `population_out`, `best_chunks`, windowed `search_many`, unit proposals and CLIP chance inputs (D6).
- [ ] 2.4 Add cargo tests for each operation, and `rust-read-core.yml` with `cargo test` and `cargo clippy`.

## 3. The serving process (Python)

- [ ] 3.1 Add the client: supervision, the writer lock, the reader thread, futures with stage deadlines, faults, restarts and the cold fallback (D1, D8).
- [ ] 3.2 Route the feed paths of D2 to the core for `rust` vaults: chunks, units, CLIP and the lexical catalogue rows.
- [ ] 3.3 Add the engine seam to every reader in the census (D4, D6): find, activation, `domain_profile_selection`, `topic_brief`, `passage_evidence`, `corpus_aware`, warm-up, the derived-drain advisory, and the CLIP-orphan and audit sweeps.
- [ ] 3.4 Add snapshot pinning, the reply check, the visible degradation of D9 and the find trace's engine name.
- [ ] 3.5 Add `caches.read_core` to status (D9). Register every core read with the canary run (D5).

## 4. Proof

- [ ] 4.1 Extend `tests/test_admitted_ranking_equivalence.py` into the differential test of D13. Add it to `tests/pr_guard_modules.txt`.
- [ ] 4.2 Add the unicode61 tokeniser probe test (D4).
- [ ] 4.3 Build CI's single core build and pass the binary to the jobs that run the differential test (D12).
- [ ] 4.4 Build the contention drill of D13 as the drill of `move-store-hot-paths-to-rust` task 3.6, with an engine arm, on manual dispatch.

## 5. Packaging

- [ ] 5.1 Build the companion distribution `evermatter-native` with maturin `bindings = "bin"`, and add the `evermatter[native]` extra.
- [ ] 5.2 Build the companion wheels in the release's `build-artifacts`, install them in every image through `--find-links`, and teach the managed install to add the extra only when a wheel matches.
- [ ] 5.3 The owner registers the PyPI trusted publisher for `evermatter-native` before the first release that publishes it.

## 6. Switch and closure

- [ ] 6.1 Run the contention drill to the bar of D13, and keep its figures in the owner's private evidence.
- [ ] 6.2 Only when the drill meets the bar, switch the owner's vault to `rust` on the personal service. Compare its activation spans before and after, and check that status names the engine.
- [ ] 6.3 Archive this change with `openspec archive` once groups 1–5 have merged and 6.1–6.2 are recorded. Run the strict gate before and after.
