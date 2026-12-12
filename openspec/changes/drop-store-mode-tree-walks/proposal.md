## Why

In store mode the vault store is canonical for pages, yet every corpus read still lists every folder of the vault. `find_corpus.corpus_sources` reads the stored pages in one query and then walks the whole tree with a `skip=` test, only to find the Markdown files that the store does not own. `StoreCorpus.other_paths` makes the same walk for every caller of `find_corpus.corpus_paths`. Find, activation, audit, the graph audit, the memory schema check and the working-set catalogue all pay it. The `skip=` test drops a stored page's file unstatted, but the walk still lists every folder that the store owns. Inside those folders the walk can find almost nothing to yield. On a large personal vault the walk takes a large share of the recall budget.

Ownership is a rule on the path. `ownership.owns_folder` says, with no I/O, whether the store owns a folder's files. Outside the owned folders, unowned Markdown lives in collection layers, outside the managed root and in a few dot-named folders. A walk can skip the owned folders and read the disk for the rest, with today's freshness.

The periodic sweep walks more than it needs to. One sweep walks the owned files, then the managed root and the whole vault again for the lexical corpus, then each collection layer.

## What Changes

- **A store-mode corpus read prunes at owned folders.** It does not list a folder that `owns_folder` owns. It lists the walk's anchor, the managed root, the unowned subtrees, the collection layers and the part folders that the store names. It applies each caller's existing entry rule to everything it lists, so symlinked, junction and reparse-point folders, hard links, conflict copies and case-variant spellings behave as today. Its listings grow with the unowned part of the vault, not with the tree.
- **Extraction part folders come from the store.** A Source page records its part count in its front matter. The read names each dot-named part folder from that record and lists only those folders.
- **One class of file leaves store-mode reads.** Markdown below a dot-named entry inside an owned folder below the managed root, other than a part folder that a stored page names, is no longer listed in store mode. The store owns and serves none of it. The sweep counts these files and reports the count, so the gap stays visible. File mode still lists them.
- **One walker serves every corpus caller.** `walk_md`, `walk_vault_md` and the working-set walk share one walker with their own entry rules. The working-set walk takes the shared entry rule: it stops following symlinked folders, and stops listing symlinked files, hard links, conflict copies and reserved files, in both modes.
- **The sweep traverses the vault once.** One traversal yields the owned files to hash and the unowned files whose rows the sweep checks. It no longer stats the projected file of a stored page in its unowned pass. Its report attributes the traversal's time. A native sweep walker is left to a later decision with a stated gate.
- **File mode keeps its walks**, apart from the working-set walk's entry rule.

Soft-fail: a setting returns store-mode reads to today's full walk, as a rollback that needs no deploy. The change adds no store table, no stored state and no server-side model.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `find-recall-efficiency`: a store-mode corpus read lists no owned folder except the anchor, the managed root and the ancestry of a known start folder, finds part folders from the store, and leaves one named class out; every corpus walk applies the shared entry rule.
- `live-index-freshness`: the store sweep traverses the vault once, reports the traversal's cost, and counts the Markdown that store-mode reads leave out.

## Impact

- **Code.** `find_corpus.py` (the shared walker, `walk_md`, `corpus_sources`, `corpus_paths`, `StoreCorpus`), `vault.py` (`walk_vault_md`), `working_set_index.py` (`_walk_kb`, `_kb_walk_member`), `extraction_parts.py` (the sweep's full descent), `vault_store/importer.py` (`sweep`, `_sweep_unowned`, `_layer_pages`), `vault_store/ownership.py` (`iter_owned`) and `lexstore.py` (`corpus_paths`). The other callers change only their walk's signature.
- **Store schema.** None.
- **Tests.** The store-read recorder gains listing and stat events. Request tests count them at two vault sizes. Parity tests compare each caller's store-mode listing with today's walk. A sweep test compares the single traversal with today's three. Junction and reparse-point cases run in the Windows CI job.
- **Measurement.** `latency-measurements.yml` gains a non-gating store-mode trend for find and the sweep. CI gates operation counts, not times.
- **Related changes.** `move-store-hot-paths-to-rust` task 3.4 moves the sweep's walk into a low-priority child; the single traversal is the walk that it moves. A native sweep walker waits on that change's pair order and stop rule and on `move-store-writer-out-of-process`'s final verdict. `make-vault-store-canonical` owns store mode and the ownership rule.
- **Docs.** `docs/capabilities.md` is generated from the command registry, and no command changes. The implementing pull request adds a user note.
