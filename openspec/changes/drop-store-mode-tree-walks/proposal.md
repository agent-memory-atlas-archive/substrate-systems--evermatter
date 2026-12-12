## Why

In store mode the vault store is canonical for pages, yet every corpus read still lists every folder of the vault. `find_corpus.corpus_sources` reads the stored pages in one query and then walks the whole tree with a `skip=` test, only to find the Markdown files that the store does not own. `StoreCorpus.other_paths` makes the same walk for every caller of `find_corpus.corpus_paths`. Find, activation, audit, the graph audit, the memory schema check and the working-set catalogue all pay it, and so do the two census walks that prove a cached corpus current. The `skip=` test drops a stored page's file unstatted, but the walk still lists every folder that the store owns. On a large personal vault the walk takes a large share of the recall budget.

Ownership is a rule on the path. `ownership.owns_folder` says, with no I/O, whether the store owns a folder's files. Inside an owned folder, the only Markdown that a walk yields and the store does not own sits below a dot-named entry: extraction part folders and hand-made dot files and folders. The importer already keeps rows for exactly those files: the file watcher routes their events to it, and its sweep judges them. A read can skip the owned folders and take those files from the rows while the watcher runs.

The periodic sweep walks more than it needs to. One sweep walks the owned files, then the managed root and the whole vault again for the lexical corpus, then each collection layer with a walk that applies no entry rule.

## What Changes

- **With a live watcher, a store-mode corpus read prunes at owned folders.** It lists the walk's anchor and the managed root, and the unowned subtrees below them, including the collection layers. It does not list an owned folder. It applies each caller's existing entry rule to everything it lists.
- **Rows serve the unowned files below owned folders.** The read takes their paths from the lexical and identity rows that the importer already derives, and from queued refresh intents, in the snapshot it already holds. It applies the caller's entry rule to each path with an `lstat` of the file and its folders, and reads each file from the disk. Contents and deletions stay as fresh as today. A new file appears once the importer commits its refresh, after the watcher's event latency; the sweep is the backstop for a missed event.
- **Without a live watcher, the read walks as today.** That covers the CLI, a service with the watcher disabled, and the time before the watcher's seed sweep completes. A setting returns store-mode reads to today's walk, as a rollback that needs no deploy.
- **The census walks take the same rule**, so the census keeps mirroring the corpus.
- **One walker serves every corpus caller.** `walk_md`, `walk_vault_md` and the working-set walk share one walker; each keeps its own name rule. The working-set walk takes the shared reserved and kind tests: it stops following symlinked folders, and stops listing symlinked files, hard links, conflict copies and reserved files, in both modes.
- **The sweep traverses the vault once, with the shared entry rule.** One traversal yields the owned files to hash and the unowned files whose rows the sweep checks. The importer stops keeping rows for symlinked and hard-linked unowned files. The sweep report attributes the traversal's time and counts the watcher's missed events.
- **Store status says how reads were served**, with an as-of time for each value and `unknown` before its first measurement.
- **A native sweep walker** is left to its own later decision, with a stated margin over the Python traversal on a CI fixture.
- **File mode keeps its walks**, apart from the working-set walk's entry rule.

The change adds no store table and no server-side model. Its one stored addition is the missed-event count, a field in the sweep's existing `store_meta` record.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `find-recall-efficiency`: with a live watcher, a store-mode corpus read lists no owned folder except the anchor and the managed root, serves the unowned files below owned folders from the importer's rows, and its census mirrors it; every corpus walk applies the shared reserved and kind tests.
- `live-index-freshness`: the store sweep traverses the vault once with the shared entry rule, reports the traversal's cost and its missed events, and store status reports how reads were served with as-of times.

## Impact

- **Code.** `find_corpus.py` (the shared walker, `walk_md`, `corpus_sources`, `corpus_paths`, `StoreCorpus`), `vault.py` (`walk_vault_md`), `working_set_index.py` (`_walk_kb`, `_kb_walk_member`), `semantic_contract.py` (`_disk_page_census`, `_build_identity_census`), `file_watcher.py` (the live-watcher predicate), `vault_store/importer.py` (`sweep`, `_sweep_unowned`, `_layer_pages`, the refresh judgement), `vault_store/ownership.py` (`iter_owned`), `lexstore.py` (`corpus_paths`) and the store status report. The other callers change only their walk's signature.
- **Store schema.** None.
- **Tests.** The store-read recorder gains listing, listed-entry and stat events. Request tests count them at two vault sizes. Parity tests compare each caller's store-mode listing, with and without a live watcher, with today's walk. Freshness tests cover create, edit, rename, delete and a Source page's move. A sweep test compares the single traversal with today's three. Junction and reparse-point cases run in the Windows CI job.
- **Measurement.** `latency-measurements.yml` gains a non-gating store-mode trend for find and the sweep. CI gates operation counts, not times.
- **Related changes.** `move-store-hot-paths-to-rust` task 3.4 moves the sweep's hashing walk into a child; the single traversal runs where that walk runs, and this change does not change the child. That change's stop rule does not decide a native sweep walker. `move-store-writer-out-of-process` does not cover the importer. `make-vault-store-canonical` owns store mode and the ownership rule, and its premise that dot-named pages are corpus inputs stands.
- **Docs.** `docs/capabilities.md` is generated from the command registry, and no command changes. The implementing pull request adds a user note.
