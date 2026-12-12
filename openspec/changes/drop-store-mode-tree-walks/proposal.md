## Why

In store mode the vault store is canonical for pages, yet requests still walk the vault tree. `find_corpus.corpus_sources` reads every stored page in one query and then walks the whole managed tree with a `skip=` test, only to find the Markdown files that the store does not own. `StoreCorpus.other_paths` makes the same walk for every caller of `find_corpus.corpus_paths`. Find, activation, audit, the graph audit, the memory schema check and the working-set catalogue all pay it. The walk lists and tests every entry of the tree, so its cost grows with the whole vault, while it yields only the few unowned files. On a large personal vault it takes a large share of the recall budget.

The importer already keeps the rows of those unowned files current. Watcher events for an unowned Markdown file reach the importer, and the periodic sweep judges every unowned file against its rows and records when it last finished. The per-call walk repeats work that the background path already does.

The periodic sweep also walks more than it needs to. One sweep walks the owned files, then walks the managed root and the whole vault again for the lexical corpus, then walks each collection layer. The second pass also stats the projected file of every stored page.

## What Changes

- **Requests list unowned files from the store.** The importer keeps an inventory of the Markdown files that the store does not own, in a new store table. The watcher's event import and the sweep both maintain it. In store mode, `corpus_sources` and `StoreCorpus.other_paths` read that inventory in the request's snapshot and filter it by the caller's path rule. A request walks no directory.
- **A request still confirms each listed file.** It runs one `lstat` per listed unowned file and applies the walk's entry rule. A deleted file and a file that became a symlink drop out at once. The cost grows with the unowned files, not with the tree.
- **Freshness has a stated bound, and an unknown state stays visible.** A new unowned file appears after its watcher event is imported, or after the next complete sweep when the event was missed. When no complete sweep is recorded, or the last one is older than twice its recorded interval, the request walks as today. Its diagnostics then say that the listing was walked and why.
- **The sweep walks the tree once.** One traversal yields the owned files to hash, the unowned inventory and the unowned files whose rows the sweep checks. It no longer stats the projected file of a stored page in its unowned pass.
- **The sweep's cost is attributed, then measured.** The sweep report splits its time into walk, hashing, unowned checks and import. Two candidate steps are judged on that evidence: trusting a page's unchanged file version as binaries already do, and a native walker. A native walker is built only when the measured walk misses the stated bar after the Python steps. It then follows the native-extension decisions of `move-store-hot-paths-to-rust`.
- **File mode does not change.** Its walks, freshness keys and caches stay as they are.

Soft-fail: an inventory that is missing, unreadable or past its bound makes the request walk as today. A failed sweep leaves the last complete record in place, so the next request sees it as stale and walks. The change adds no server-side model.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `find-recall-efficiency`: in store mode, a corpus read lists unowned files from the store inventory without a tree walk, within a stated freshness bound, and walks only when the inventory is unknown or stale.
- `live-index-freshness`: the store sweep keeps the unowned inventory in one traversal of the tree, reports what each part of the sweep cost, and the watcher's event import updates the inventory between sweeps.

## Impact

- **Code.** `find_corpus.py` (`corpus_sources`, `StoreCorpus`, `corpus_paths`), `vault_store/importer.py` (`sweep`, `_judge_unowned`, `_sweep_unowned`, `_record_unowned_sweep`), `vault_store/read.py` (the sweep record and readiness), `vault_store/ownership.py` (the owned walk), `lexstore.py` (`corpus_paths`) and the store schema and its schema-walk registry. The per-call callers keep their code; each one already passes its walk and, where needed, its path rule.
- **Store schema.** One new table, created by the store's schema migration. It holds no canonical data, and the sweep rebuilds it. Rollback to file mode ignores it.
- **Tests.** Request-level tests count directory listings through the existing store-read recorder, extended to see directory listings. Parity tests compare each caller's listing with its walk. A sweep test compares the new traversal with today's walks.
- **Measurement.** `scripts/latency_curve.py` gains a store-mode arm on the synthetic vault. `latency-measurements.yml` runs it as a non-gating trend, and manual dispatch runs it for a verdict. CI gates operation counts, not times.
- **Related changes.** `move-store-hot-paths-to-rust` task 3.4 moves the sweep's walk into a low-priority child. The single traversal here is the walk that it moves, and the serving process writes the inventory rows the child reports. Any native walker uses that change's companion distribution (D5) and its rule that native code opens no SQLite file (D1). `make-vault-store-canonical` owns store mode and the importer contract that this change extends.
- **Docs.** `docs/capabilities.md` is generated from the command registry, and no command changes, so it needs no update. The implementing pull request adds a user note.
