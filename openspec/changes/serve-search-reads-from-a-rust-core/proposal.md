## Why

Recall and context compilation are slow under load, and the target is well under a second. A request spends most of each stage waiting, not on its own CPU. It waits for the interpreter lock (the GIL) and for a core, behind the store thread, the background passes and other requests in the same Python process. Spike 1 (`move-store-hot-paths-to-rust` D2) showed that a native call inside that process does not remove those waits. The lexical stage's time lay in admission and in the FTS5 candidate match, outside what an in-process call replaces.

The owner has decided to build the critical serving parts in Rust, and not to serve from one process. The search indexes are the largest shared state that every request reads. A separate process can hold them and answer many reads at once, outside the GIL. Python keeps governance, the registries and the surfaces.

## What Changes

- **A read core.** A new Rust process, supervised by the serving process, holds the resident search indexes of each vault that selects it: the vector chunk and semantic-unit matrices, the lexical postings and the CLIP matrix. It selects candidates, computes statistics, ranks them and runs filtered KNN on a thread pool. It opens no SQLite file.
- **Python feeds the core.** Today's cache-maintenance code reads the sidecars and the lexical catalogue in bounded batches. It sends each batch to the core instead of filling Python's own matrices and postings. The serving process therefore keeps one resident copy of each index, in the core.
- **Governance stays in Python.** Python decides the admitted set and sends its identity with the caller's snapshot. The core ranks over that set only. Python decides every returned candidate again through today's admission and receipt path. The core can change how fast a caller gets an answer, never which pages the caller sees or their order.
- **Exact snapshots.** A lexical read is served at exactly the snapshot that Python's admission decided on. Vector and CLIP reads keep today's rule: they never wait, and they mask pages whose vectors lag.
- **Visible degradation and a cold fallback.** A slow reply degrades its stage as a budget skip does. Repeated crashes or protocol errors switch the vault to the Python read path, which loads lazily as it does today. Status names the engine and the reason for a fallback.
- **A per-vault setting.** The read engine is `python` (the default) or `rust`. Switching back needs no data conversion.
- **A companion distribution.** The core ships as the binary of an optional companion distribution, in the shape that `move-store-hot-paths-to-rust` D5 records. Platforms without a companion wheel keep the Python read path.

Soft-fail: a vault on `python` runs today's code unchanged. A vault on `rust` falls back to `python` after repeated core failures.

## Capabilities

### New Capabilities

- `search-read-core`: a separate process serves the resident search indexes. The capability covers the governance boundary, the snapshot rules, the feed, request priority, failure and fallback, status and the per-vault setting.

### Modified Capabilities

- `software-release`: the companion distribution with the read core binary, its wheels and every install path's handling of it.

## Impact

- **Code.** A new crate `native/read-core/`. A Python client and its supervision. The readers of the three indexes get an engine seam: find, activation (`working_set`, `working_set_runtime`), `domain_profile_selection`, `topic_brief`, `passage_evidence`, `corpus_aware`, warm-up, and the CLIP-orphan and audit sweeps. The feed changes the cache-maintenance code in `embedding_index.py`, `clip_index.py` and `lexstore.py`.
- **Tests.** A differential test compares the two engines on rankings, candidate sets and withheld pages, and joins the per-PR guard modules. Cargo tests cover the crate. A frame-schema test fails when a binding drifts.
- **Build and CI.** CI builds the core once per run and passes the binary to the jobs that need it. The release builds the companion wheels. A plain `uv sync` needs no Rust toolchain.
- **Operations.** One supervised child process for each serving process, started only when a vault selects `rust`. A contention drill gates the switch of any real vault.
- **Related changes.** `move-store-hot-paths-to-rust` holds spike 1, the background interim (D3) and the companion shape (D5). `move-store-writer-out-of-process` holds the store writer. Admission caching across requests is separate work, and the drill reports results with and without it.
