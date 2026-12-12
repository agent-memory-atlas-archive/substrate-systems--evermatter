## 1. Instruments and red-first tests

Write these tests first. Each one fails on today's code where it says so, and passes after the group that it names.

- [ ] 1.1 Extend `record_store_reads` (`tests/test_vault_store_graph_readers.py`) with `listings`, `entries` and `stats` events. Record each `os.scandir` and `os.listdir` call on a folder inside the vault and the number of entries it returns, each `os.stat` and `os.lstat` call on a path inside it, and each held-filesystem `children` or `enumerate` call, whatever the path's owner.
  - Proof: a test runs `vault.walk_vault_md` under the recorder and reads one `listings` event per folder that the walk entered, with each folder's entry count.
- [ ] 1.2 Build one parity fixture in both managed-root layouts. It holds collection layers, a part folder with a surplus part, an orphan part folder, a raw-marked Source with its parts, a dot-named Markdown file and a hand-made dot-named folder in the managed root and in an owned folder below it, reserved families, an excluded folder, a symlinked folder, a symlinked file, a case-variant folder spelling, a conflict copy and a hard link. Add a junction and a reparse point in the `windows-held-filesystem` CI job.
  - Proof: today's `walk_md`, `walk_vault_md` and `_walk_kb` each run over it, and the test records their yields as the baseline.
- [ ] 1.3 Add a parity test for every caller listed in the design's Context and for both census walks. Compare each store-mode listing, with a live watcher and without one, with today's walk minus the store-owned paths.
  - Proof: each listing equals the expected set on the fixture of 1.2, after group 4.
- [ ] 1.4 Add a store-mode count test: a find, an activation and an audit at two vault sizes with the same unowned files, with a live watcher.
  - Proof: on today's code the larger vault makes more `listings` and `entries` events. After group 4 both sizes make the same numbers of all three events, and no owned folder is listed except the anchor and the managed root.
- [ ] 1.5 Add a store-mode freshness test with no watcher: create an unowned Markdown file in a layer and outside the managed root, then delete one.
  - Proof: the next find lists the new files and drops the deleted one, and the audit does not count the deleted file as a link target.
- [ ] 1.6 Add a store-mode freshness test with a live watcher: create, edit, rename and delete a dot-named file below an owned folder. Then move a Source page with parts, once normally, once with a kill before the folder rename, and once with the new folder name taken.
  - Proof: an edit and a delete show at the next read. A new file and a rename's new path show once the importer commits, and not before. Each move case reads as design D2 says. A file created with the watcher's events dropped shows after the next sweep.
- [ ] 1.7 Add a file-mode test: find, activation and audit on a file-mode vault walk as today.
  - Proof: their `listings` events and results equal today's, except `_walk_kb`'s entry rule (D4).

## 2. The shared walker (D4)

- [ ] 2.1 Add the shared walker to `find_corpus`, with an entry rule composed of a name rule, the reserved test and a kind test, an optional prune test and row-served paths. Make `walk_md`, `walk_vault_md` and `_walk_kb` use it, each with its own name rule. Read the entry type from the listing, with `DirEntry.is_junction()` where it exists, and `lstat` only files.
  - Proof: the baseline of 1.2 is unchanged for `walk_md` and `walk_vault_md`, including the excluded folder, and the recorder shows no `lstat` of a folder.
- [ ] 2.2 Give `_walk_kb` the shared reserved and kind tests and the conflict-copy test, and add the conflict-copy and reserved tests to `_kb_walk_member`.
  - Proof: on the fixture, `_walk_kb` no longer yields the symlinked, hard-linked, conflict-copy or reserved entries, in both modes.

## 3. One traversal per sweep (D5)

- [ ] 3.1 Replace `ownership.iter_owned`, `lexstore.corpus_paths` and `_layer_pages` in the sweep with one traversal that yields D5's two sets with the shared walker's rules.
  - Proof: a parity test on the fixture of 1.2 compares the owned set with `iter_owned`'s and the row-check set with today's minus the symlinked and hard-linked files. The recorder shows each folder listed at most once per sweep, and no stat of a stored page's file outside the owned pass.
- [ ] 3.2 Make the importer judge an unowned file present only when the shared entry rule admits it, for an event and in the sweep.
  - Proof: after a sweep, a symlinked and a hard-linked file in a layer and below an owned folder have no lexical or identity row; after an event for one, still none.
- [ ] 3.3 Add the traversal's wall time and process CPU to the sweep report, beside hashing and import, and the count of unowned files found with no row and no queued intent.
  - Proof: a sweep test reads the timings, and the count equals the files that the test created with the watcher's events dropped.
- [ ] 3.4 If `move-store-hot-paths-to-rust` task 3.4 has landed, run the traversal where that task runs the hashing walk, without changing its child.
  - Proof: when that task has landed, a test shows the request process running no traversal.

## 4. The pruned read (D1 to D3, D6)

- [ ] 4.1 Add the live-watcher predicate to `file_watcher`: an importer, a successful seed sweep, live dispatch and reconcile threads and observer, and no stop.
  - Proof: a test reads false before the seed completes, true after it, and false after the observer stops.
- [ ] 4.2 Select the row-served paths in the read's snapshot: the importer's lexical and identity rows and queued `refresh` intents, prefiltered by a dot-named component and confirmed by `ownership.classify_by_rule` and `owns_folder`. Memoise the result per store revision.
  - Proof: on the fixture, the selection equals the rule-2 class, and a second read at the same revision runs no query.
- [ ] 4.3 Make `corpus_sources` and `StoreCorpus.other_paths` prune at owned folders and take the row-served paths with a live watcher, applying the caller's entry rule by `lstat` of each file and each distinct folder above it. Walk as today without one. Add the setting that returns store-mode reads to today's walk.
  - Proof: tests 1.3 to 1.6 pass, and `extraction_parts.sweep` still reports the orphan part.
- [ ] 4.4 Give `_disk_page_census` and `_build_identity_census` the same rule, each with its own entry rule.
  - Proof: the census parity cases of 1.3 pass, and a new row-served file fails the cached corpus's proof.
- [ ] 4.5 Add D6's line to store status.
  - Proof: a test reads `unknown` for each value before the first sweep, and each value with its as-of time after it; a process without a live watcher reads "walked".

## 5. Measurement

Measured numbers stay in the owner's private evidence.

- [ ] 5.1 Add a store-mode trend to `latency-measurements.yml`: find and a sweep on the synthetic vault, today's code against the change on the same runner. It does not gate.
  - Proof: one nightly run reports both figures for both builds.
- [ ] 5.2 Record, for a later proposal, whether a native sweep walker meets D5's margin on its fixture, citing the run.
  - Proof: this task records each condition as met, not met or not yet measured.

## 6. Delivery

- [ ] 6.1 Add one user note in the pull request that ships group 4, as `user-notes/README.md` says.
  - Proof: the `User note decision` check passes.
- [ ] 6.2 Archive this change with `openspec archive` once groups 1 to 5 have merged. Run the strict gate before and after.
  - Proof: the strict gate passes before and after the archive.
