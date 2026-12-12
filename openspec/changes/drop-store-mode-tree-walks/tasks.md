## 1. Instruments and red-first tests

Write these tests first. Each one fails on today's code where it says so, and passes after group 2.

- [ ] 1.1 Extend `record_store_reads` (`tests/test_vault_store_graph_readers.py`) with `listings` and `stats` events. Record each `os.scandir` and `os.listdir` call on a folder inside the vault, each `os.stat` and `os.lstat` call on a path inside it, and each held-filesystem `children` or `enumerate` call, whatever the path's owner.
  - Proof: a test runs `vault.walk_vault_md` under the recorder and reads one `listings` event per folder that the walk entered.
- [ ] 1.2 Build one parity fixture in both managed-root layouts. It holds collection layers, a declared part folder with a surplus part, an orphan part folder, a raw-marked Source with its parts, a dot-named Markdown file and a dot-named folder in the managed root and in an owned folder below it, reserved families, a symlinked folder, a symlinked file, a case-variant folder spelling, a conflict copy and a hard link. Add a junction and a reparse point in the `windows-held-filesystem` CI job.
  - Proof: today's `walk_md`, `walk_vault_md` and `_walk_kb` each run over it, and the test records their yields as the baseline.
- [ ] 1.3 Add a parity test for every caller listed in the design's Context. Compare each caller's store-mode listing with today's walk, minus the store-owned paths and D2's class.
  - Proof: each listing equals the expected set on the fixture of 1.2. The test fails on today's code only for D2's class.
- [ ] 1.4 Add a store-mode count test: a find, an activation and an audit at two vault sizes with the same unowned files and part folders.
  - Proof: on today's code the larger vault makes more `listings` events. After group 2 both sizes make the same number, and no owned folder is listed except the anchor, the managed root and start folders' ancestors.
- [ ] 1.5 Add a store-mode freshness test: create an unowned Markdown file in a layer and outside the managed root, then delete one, with no watcher and no sweep.
  - Proof: the next find lists the new files and drops the deleted one, and the audit does not count the deleted file as a link target.
- [ ] 1.6 Add a file-mode test: find, activation and audit on a file-mode vault walk as today.
  - Proof: their `listings` events and results equal today's, except `_walk_kb`'s entry rule (D3).

## 2. The shared walker and the pruned read (D1 to D3)

- [ ] 2.1 Add the shared walker to `find_corpus`, with an entry rule, an optional prune test and start folders. Make `walk_md`, `walk_vault_md` and `_walk_kb` use it with their own entry rules. Extend `walk_entry_admits` to admit a start folder through its ancestry, following the listed spelling, then the case key.
  - Proof: the baseline of 1.2 is unchanged for `walk_md` and `walk_vault_md`, and the case-variant and symlinked-ancestor cases pass.
- [ ] 2.2 Give `_walk_kb` the shared entry rule, and add the conflict-copy and reserved tests to `_kb_walk_member`.
  - Proof: on the fixture, `_walk_kb` no longer yields the symlinked, hard-linked, conflict-copy or reserved entries, in both modes.
- [ ] 2.3 Select the stored Source pages that declare parts in the read's snapshot, and name their unowned part folders with `folder_for`. Build the JSON path from `extraction_parts.SOURCE_FIELDS` and decide with `count_of`.
  - Proof: on the fixture, the read lists the declared part folder with its surplus part, and not the orphan folder.
- [ ] 2.4 Make `corpus_sources` and `StoreCorpus.other_paths` walk with the prune test and the start folders in store mode. Let `extraction_parts.sweep` ask for a full descent. Add the setting that returns store-mode reads to the full walk.
  - Proof: tests 1.3 to 1.6 pass, and `extraction_parts.sweep` still reports the orphan part.

## 3. One traversal per sweep (D4)

- [ ] 3.1 Replace `ownership.iter_owned`, `lexstore.corpus_paths` and `_layer_pages` in the sweep with one traversal that yields D4's three sets.
  - Proof: a parity test on the fixture of 1.2 compares the owned and row-check sets with today's walks. The recorder shows each folder listed at most once per sweep, and no stat of a stored page's file outside the owned pass.
- [ ] 3.2 Add the traversal's wall time and process CPU to the sweep report, beside hashing and import. Report the count of D2's class in the sweep report and in store status.
  - Proof: a sweep test reads the timings and the count, which equals the class's Markdown files on the fixture.
- [ ] 3.3 Coordinate with `move-store-hot-paths-to-rust` task 3.4. If 3.4 has landed, run the traversal in its child, and import what it reports in the serving process.
  - Proof: when 3.4 has landed, a test shows the request process running no traversal.

## 4. Measurement

Measured numbers stay in the owner's private evidence.

- [ ] 4.1 Add a store-mode trend to `latency-measurements.yml`: find and a sweep on the synthetic vault, today's code against the change on the same runner. It does not gate.
  - Proof: one nightly run reports both figures for both builds.
- [ ] 4.2 Record whether a native sweep walker meets D4's conditions for a later proposal, citing the measurement that answers each.
  - Proof: this task records each condition with met, not met or not yet measured.

## 5. Delivery

- [ ] 5.1 Add one user note in the pull request that ships group 2, as `user-notes/README.md` says.
  - Proof: the `User note decision` check passes.
- [ ] 5.2 Archive this change with `openspec archive` once groups 1 to 4 have merged. Run the strict gate before and after.
  - Proof: the strict gate passes before and after the archive.
