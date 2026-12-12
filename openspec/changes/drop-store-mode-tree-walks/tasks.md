## 1. Red-first request-level tests

Write these tests first. Each one fails on today's code where it says so, and passes after group 2.

- [ ] 1.1 Extend `record_store_reads` (`tests/test_vault_store_graph_readers.py`) with a `listings` event. Record each `os.scandir` and `os.listdir` call on a directory inside the vault, and each held-filesystem `children` or `enumerate` call, whatever the path's owner.
  - Proof: a test runs `vault.walk_vault_md` under the recorder and reads one `listings` event per directory that the walk entered.
- [ ] 1.2 Add a store-mode test: with a current inventory, a find and an activation list no directory of the vault. Results include the stored pages and one unowned file in a collection layer and one outside the managed root.
  - Proof: the test fails on today's code with `listings` events, and passes after group 2 with none.
- [ ] 1.3 Add a store-mode test at two vault sizes with the same unowned files. One corpus read makes the same number of filesystem calls in both.
  - Proof: the test fails on today's code, where the larger vault makes more calls, and passes after group 2.
- [ ] 1.4 Add a store-mode test: create an unowned Markdown file outside Evermatter. Run the importer's event import for its path, then find. Repeat with no event import, then run a sweep, then find.
  - Proof: in both orders, find returns the file after the import or the sweep. It lists no directory while the inventory is current.
- [ ] 1.5 Add a store-mode test: delete a listed unowned file outside Evermatter, with no event import or sweep. Run find and the audit that resolves links.
  - Proof: neither lists the file, and the audit does not count it as a link target.
- [ ] 1.6 Add a store-mode test for the stale states: no sweep record, a record older than two recorded intervals, and an unreadable inventory. Add the setting that forces the walk.
  - Proof: in each state, find walks as today and returns today's results. Its diagnostics name a walk and the reason, beside `unowned_rows_as_of`.
- [ ] 1.7 Add a parity test for every caller listed in the design's Context. On one fixture, compare each caller's store-mode listing with its walk minus the store-owned paths. The fixture holds dot folders, skip folders, a conflict copy, a symlink, a hard link, collection layers and reserved families, in both managed-root layouts. A caller whose walk has no path-only rule keeps its walk, and this task records it.
  - Proof: each caller's listing equals its walk's, and the task names every caller that keeps its walk.
- [ ] 1.8 Add a file-mode test: find, activation and audit on a file-mode vault walk the tree as today.
  - Proof: their `listings` events and results equal today's.

## 2. The unowned inventory and the request path (D1 to D4)

- [ ] 2.1 Add the inventory table to the store schema and its migration, and classify it in the schema-walk registry.
  - Proof: the registry test passes, a migrated store holds the empty table, and rollback to file mode ignores it.
- [ ] 2.2 Write the inventory in the event import: `_judge_unowned` adds, updates or removes the row of the path that the event names.
  - Proof: tests 1.4 and 1.5 pass on the event path.
- [ ] 2.3 Replace the inventory from a whole sweep, and add the effective reconcile interval to the sweep record. A sweep that left a file unjudged keeps the previous inventory and record.
  - Proof: a test with an unreadable folder keeps the previous inventory and record, and a whole sweep replaces both.
- [ ] 2.4 Make `corpus_sources` and `StoreCorpus.other_paths` read the inventory, filter it by the caller's path rule and confirm each row with one `lstat`. Keep the walk when the inventory is not current, and add the setting.
  - Proof: tests 1.2 to 1.8 pass.
- [ ] 2.5 Add the listing's source and the walk reason to find's store diagnostics and to store status.
  - Proof: test 1.6 reads both, and the reasons come from one closed set in `vault_store/read.py`.

## 3. One traversal per sweep (D5, D6)

- [ ] 3.1 Add the four timings to the sweep report, each with wall time and process CPU: traversal, hashing, unowned checks and import.
  - Proof: a sweep test reads all four from the report.
- [ ] 3.2 Replace the owned walk, `lexstore.corpus_paths` and `_layer_pages` in the sweep with one traversal that yields D5's three sets.
  - Proof: a parity test on the fixture of 1.7 compares each set with today's walks, and the recorder shows each directory listed at most once per sweep.
- [ ] 3.3 Coordinate with `move-store-hot-paths-to-rust` task 3.4. If 3.4 has landed, run the traversal in its child, and have the serving process write the inventory that the child reports.
  - Proof: when 3.4 has landed, a test shows the request process running no traversal. The serving process writes the reported inventory, and the child's store connection refuses a write.
- [ ] 3.4 Judge page-version trust (D6) on the attribution of 4.2. When hashing holds most of the sweep's time, trust a page's unchanged `FileVersion` where the held filesystem reports a change time. Add a setting that returns to hashing every page.
  - Proof: this task records the verdict. When trust ships, a test that edits a page and restores its modification time still imports the edit. A test on a backend without a change time hashes every page.

## 4. Measurement (D7)

Measured numbers stay in the owner's private evidence. Each task records its verdict here.

- [ ] 4.1 Add a store-mode arm to `scripts/latency_curve.py`. Build the synthetic vault at two sizes, migrate it to store mode and add a fixed set of unowned files. Time find, count its listings and `lstat` calls, and report the sweep's four timings.
  - Proof: a scratch run on today's code reports every figure for both sizes.
- [ ] 4.2 Run the arm on today's code and on the change, on the same runner, with five repeats each on manual dispatch. Add one nightly repeat to `latency-measurements.yml` as a non-gating trend.
  - Proof: this task records, per path, whether the change beats today's code beyond the spread, and names the private report.
- [ ] 4.3 Judge the native walker's bar to build (D7) on 4.2's evidence, after 3.4's verdict, and after `move-store-hot-paths-to-rust` task 3.4 when it has landed.
  - Proof: this task records each condition of the bar with pass or fail. When the bar is not met, this task closes group 5.

## 5. A native walker (only when 4.3 meets the bar to build)

- [ ] 5.1 Build the traversal natively, in the companion distribution as part of the `native` extra. It opens no SQLite file. The Python traversal stays the fallback, and a setting turns the native walker off.
  - Proof: the parity test of 3.2 passes against both walkers. The SQLite-link build check of `move-store-hot-paths-to-rust` passes, and status names the walker that ran.
- [ ] 5.2 Judge D7's bar to ship with the arm of 4.1, five repeats each.
  - Proof: this task records each criterion with pass or fail and names the private report. When the walker fails, remove it before archive.

## 6. Delivery

- [ ] 6.1 Add one user note in the pull request that ships group 2, as `user-notes/README.md` says.
  - Proof: the `User note decision` check passes.
- [ ] 6.2 Archive this change with `openspec archive` once groups 1 to 4 have merged, and group 5 has merged or closed. Run the strict gate before and after.
  - Proof: the strict gate passes before and after the archive.
