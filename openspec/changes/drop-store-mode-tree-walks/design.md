## Context

In store mode the vault store holds every page's bytes, and Markdown files are a projection. A small set of Markdown files stays outside the store: pages in a collection layer, pages outside the managed root folder, and files at paths that the store does not own. This design calls them unowned files.

Two paths still walk the vault tree in store mode.

**Per call.** `find_corpus.corpus_sources` (`src/evermatter/find_corpus.py:614-636`) reads the stored pages in one snapshot query. It then calls `disk_walk(skip=...)` over the caller's whole tree, with `_store_owned_path` (`find_corpus.py:572-579`) as the skip test, only to find the unowned files. `StoreCorpus.other_paths` (`find_corpus.py:476-483`) makes the same walk for every caller of `corpus_paths` (`find_corpus.py:535-569`). The walk lists every directory and tests every entry. Its cost grows with the tree, and it yields only the unowned files. The callers are:

- through `corpus_pages` (`find_corpus.py:639`): `activation.py:79`, `audit.py:2826` and `memory_schema.py:2798`;
- through `corpus_sources`: `audit.py:3375` and `epistemic_graph.py:15790`;
- through `corpus_paths`: `find.py:1187` (find's candidate walk), `context_catalogue.py:998-1003` and `working_set_index.py:1410-1413` (both with `working_set_index._walk_kb`, `working_set_index.py:1080`), `audit.py:3647`, `vault.py:11192`, `semantic_contract.py:6150`, `sidecar_repair.py:210`, `record_governance.py:1505`, `extraction_parts.py:769` and `tui/backend.py:498`.

**Periodic.** `file_watcher._sweep_store` (`file_watcher.py:2074`) runs `Importer.sweep` (`vault_store/importer.py:346-398`) once per reconcile interval. The interval comes from the watcher policy (`file_watcher.py:1427-1428`, `mode.py:60-61`): a default and a longer quiet-mode value. One sweep makes four walks:

1. `ownership.iter_owned` (`importer.py:365`, `ownership.py:226`) walks the managed root for owned files, and the sweep hashes every page.
2. `_sweep_unowned` (`importer.py:1357-1397`) calls `lexstore.corpus_paths` (`lexstore.py:7582`). `_walk_entries` (`lexstore.py:9616-9652`) walks the managed root, then the whole vault, with no `skip=` test. It applies the recall policy and stats every member, including the projected file of each stored page.
3. `_layer_pages` (`importer.py:1426-1434`) walks each collection layer with `rglob`.

**What the background path already keeps.** In store mode the watcher hands each unowned Markdown event to the importer (`file_watcher.py:1595-1609`). `_settle` routes it to `_judge_unowned` (`importer.py:709-711`, `1331-1355`), which refreshes the file's lexical and identity rows. After a sweep that judged every unowned file, `_record_unowned_sweep` (`importer.py:1399-1423`) writes `{"revision", "at", "corpus_files"}` under `read.UNOWNED_SWEEP` (`vault_store/read.py:923`). Readiness carries it as `unowned_rows_as_of` (`read.py:888`, `913`), and find's diagnostics show it (`find.py:301`), as does store status (`vault_store/mode.py:408`).

**Hashing.** The sweep always hashes a page: its docstring makes the hash the only test for a page (`importer.py:347-354`). A binary whose `FileVersion` is unchanged is not read again (`importer.py:368-372`, `vault_store/projector.py:1620-1635`). `FileVersion` holds the identity, size, `mtime_ns` and `change_time_ns` (`held_fs.py:158-164`). The trusted versions live in process memory (`Importer._clean`), so the first sweep after a start hashes everything.

**The read recorder.** `record_store_reads` (`tests/test_vault_store_graph_readers.py:223`) watches `os.stat`, `os.lstat`, `os.scandir`, the open calls and the held filesystem's calls. It records an event only for an owned page path. A tree walk tests no owned page, because the walk skips those entries unstatted, so the recorder does not see the walk today.

## Goals / Non-Goals

**Goals**

- A store-mode request lists unowned files without a tree walk. Its filesystem calls grow with the unowned files it lists, not with the tree.
- What a request sees between an outside change and the next watcher import or sweep is stated, and a stale or unknown listing stays visible.
- The sweep walks the tree once and reports what each part costs.
- A native walker is decided by measurement against a stated bar.

**Non-Goals**

- File mode. Its walks, freshness keys and caches stay as they are.
- The rows of unowned files. Their freshness stays as `make-vault-store-canonical` specifies: the watcher import and the sweep keep them.
- Governance files. `_Governance` and `_access.yaml` stay disk-canonical, and their census walk (`governance/artifact_census.py:449`) does not change.
- Admission. Python keeps permission, admission and orchestration. A listed file passes admission before anything parses it, as today (`find_corpus.py:615-619`).

## Decisions

### D1. The importer keeps an inventory of unowned files in the store

A new store table holds one row for each unowned Markdown file that a per-call walk would reach. A row holds the vault-relative path and the `FileVersion` that the importer last observed. The table holds no canonical data. The sweep rebuilds it in full, and a write to it moves no store revision, as the sweep record does today (`read.py:921-923`). Readers detect a change in the listing through the corpus freshness key, which includes every listed path (`find_corpus.walk_freshness_key`, `find_corpus.py:430-449`).

The importer writes the table on two paths:

- **Event import.** `_judge_unowned` adds, updates or removes the row of the path that the event names, in the same store work as the row refresh.
- **Sweep.** The sweep replaces the table's contents from its traversal (D5). It replaces them only when the traversal was whole, under the rule that `_record_unowned_sweep` already follows (`importer.py:388-394`).

Membership is the union of the per-call walks: `find_corpus.walk_md` over the managed root, `vault.walk_vault_md` over the vault and `working_set_index._walk_kb`. Each has a path-only form already: `find_corpus.kb_walk_member` (`find_corpus.py:660`), `read.walk_member` (`read.py:740`) and `working_set_index._kb_walk_member` (`working_set_index.py:1061`). A file enters the inventory when it passes the shared entry rule (`find_corpus.entry_kind`, `find_corpus.py:694`) and any of the three path rules. It stays out when the store owns its path by `ownership.classify`, which is the per-call skip test.

Alternatives considered:

- **Read the lexical and identity rows instead.** Rejected. Those rows follow the recall policy (`lexstore.py:9637-9643`), so a withheld file has none. The per-call walk lists such files today, and audit and graph checks read them. The importer's memory of rowless files (`Importer._rowless`) is per process.
- **Cache the walk in process memory, invalidated by the watcher.** Rejected. A CLI process and a fresh service still walk once, and each process keeps its own copy. The store is the one place that every reader already opens.
- **Make the walk faster.** Rejected as the first step. A faster walk still lists the whole tree for a few files. D7 keeps this option for the sweep, which must list the tree.

### D2. A request confirms each listed file with one `lstat`

In store mode, `corpus_sources` and `StoreCorpus.other_paths` read the inventory in the request's snapshot. They keep each row that the caller's path rule admits: the caller's `member` when it passes one, otherwise `read.corpus_member(rel, scope)` (`read.py:725-732`). This is the contract that `corpus_paths` already states for stored pages (`find_corpus.py:549-553`). The request then runs one `lstat` per kept row and applies `entry_kind`. A missing file, a symlink or a file with another hard link drops out, as the walk would drop it.

The `lstat` keeps a deletion visible at once. Audit adds a listed path to its link targets before it reads the file (`audit.py:3375-3386`), and `corpus_sources` documents that an unreadable file still counts as a link target. Without the `lstat`, a deleted unowned file would stay a link target until its event import.

A caller whose walk has no path-only rule keeps its walk. Task 1.7 audits every caller listed in Context for this.

### D3. Freshness bound, and the walk when the inventory is unknown or stale

What a store-mode request sees for an unowned file:

- **An edit to a listed file.** The request reads the file's current bytes or signature, as today.
- **A deleted or replaced file.** The request's `lstat` drops it at once (D2).
- **A new file.** The request lists it after the importer handles its watcher event. When the event is missed, it lists it after the next complete sweep. The bound is the reconcile interval plus one sweep.

The sweep record gains the reconcile interval that the watcher ran the sweep under, read from the watcher policy, quiet mode included. The inventory is current when the record exists, holds an interval, and its `at` is less than two intervals old. Two intervals allow one sweep to run for up to one interval before the listing counts as stale. A sweep begins one interval after the previous one ends, and `at` records the start of the last complete sweep.

When the inventory is not current, the request walks as today. This covers a store that a migration just created, a service that is stopped while a CLI reads the vault, a sweep that keeps failing and a record from an older build. The request's diagnostics name the source of the listing and the reason for a walk, beside `unowned_rows_as_of`. The reasons are a closed set that this change defines: no complete sweep, stale sweep and unreadable inventory. A setting returns every request to the walk, as a rollback that needs no deploy.

Alternatives considered:

- **Serve the inventory whatever its age, with a notice.** Rejected. A service that is stopped would leave new files out for an unbounded time. The walk is today's correct answer, and the diagnostic keeps the state visible.
- **A fixed age bound.** Rejected. Quiet mode lengthens the interval, so a fixed bound would mark a healthy quiet service stale. The writer records the interval that it ran under.

### D4. Each rule, value and format stays in one place

The inventory's membership reuses the three path rules and `entry_kind`. It adds no list of folders or names. The stale bound reads the recorded interval, and the factor of two lives once, in `vault_store/read.py`, beside `UNOWNED_SWEEP`. The diagnostic reasons are a closed set that this spec fixes, not a vocabulary. `file_watcher.RECONCILE_INTERVAL_SECONDS` (`file_watcher.py:103`) already copies `mode._DEFAULT_RECONCILE_INTERVAL_SECONDS` (`mode.py:60`). This change reads neither constant, and it reports that copy as debt.

### D5. The sweep walks the tree once

One traversal of the vault replaces the four walks. It yields three sets:

- the owned files, which must equal what `iter_owned` yields, with its `on_skip` reports for a partial walk;
- the inventory of D1;
- the unowned files whose rows the sweep checks, which must equal today's `lexstore.corpus_paths` plus `_layer_pages`, without the held paths.

The traversal never stats the projected file of a stored page outside the owned pass. Parity tests compare each set with today's walks on one fixture. The fixture covers dot folders, skip folders, conflict copies, symlinks, hard links, collection layers, reserved families and both managed-root layouts.

This traversal is the walk that `move-store-hot-paths-to-rust` task 3.4 moves into a low-priority child. When 3.4 lands first, the traversal runs in the child, and the child reports the inventory with the changed paths. The serving process writes the inventory, because the child never writes the store.

### D6. Attribute the sweep, then judge page-version trust

The sweep report gains four timings, each with wall time and process CPU: the traversal, hashing, the unowned checks and the import. The report already carries `corpus_files` and `corpus_seconds` (`importer.py:233-236`).

Page-version trust is a candidate, judged on that attribution. A sweep would skip hashing a page whose `FileVersion` matches the version that the last sweep hashed, as binaries already do. The change time is the part that makes this safe. A tool can restore a file's modification time after an edit, but the change time still moves. A trust rule on identity, size and modification time alone would miss that edit. The rule applies only where the held filesystem reports a change time that moves on every write. An event import still hashes every file, and the first sweep after a start still hashes every page. Trust ships only when hashing holds most of the sweep's time after D5. A setting then returns the sweep to hashing every page.

### D7. A native walker only on measured evidence

**The instrument.** `scripts/latency_curve.py` gains a store-mode arm. It builds the synthetic vault with `scripts/synth_vault.py` at two sizes, migrates it to store mode and adds a fixed set of unowned files. For the per-call path it times find and counts directory listings and `lstat` calls. For the sweep it reports D6's timings. Each comparison runs today's code and the change on the same runner, in the same job. `latency-measurements.yml` runs one repeat nightly as a non-gating trend. A verdict uses five repeats on manual dispatch. CI gates operation counts, never times, as `find-recall-efficiency` requires ("Structural Scaling Is The CI Gate").

**The bar to build.** A native walker is built only when both hold after D5, after D6's verdict, and after task 3.4 when it has landed:

- the traversal's wall time on the larger fixture is more than a tenth of the default reconcile interval, or the contention drill of `move-store-hot-paths-to-rust` (its D3) fails because of the sweep;
- the traversal, not hashing or import, holds most of the sweep's time.

Once the traversal runs in the child, it no longer holds the serving process's GIL. A native walker could then only shorten the freshness bound and save host CPU, so this measurement comes last.

**The bar to ship.** The native traversal's wall time and CPU are each at most half of the Python traversal's. Its slowest repeat beats the Python traversal's fastest. It yields the same three sets on the parity fixture.

**Routing.** A native walker follows `move-store-hot-paths-to-rust`. It ships in the companion distribution as part of the `native` extra (D5 there) and opens no SQLite file (D1 there). The Python traversal stays the fallback and produces the same sets. A setting turns the native walker off, and status reports which walker ran.

## Risks / Trade-offs

- **A missed event hides a new file until the next sweep.** That is today's bound for the rows of unowned files too. The listing gains no new staleness class, and the diagnostics show its age.
- **The inventory adds a table to the store.** It holds one row per unowned file. The schema-walk registry classifies it, and migration creates it empty, so the first requests walk until the first sweep completes.
- **A vault with many unowned files pays one `lstat` per file per request.** That cost is the walk's cost minus its listings, so it is never worse than today.
- **Parity drift between the traversal and the per-call walks.** A later change to one walk rule could break parity. The parity tests compare each caller's listing with its walk, so such a change fails them.
- **Scale.** A request runs one indexed query on the inventory and one `lstat` per kept row. The sweep remains one pass over the tree per interval, off the request path.

## Migration Plan

1. Ship the schema migration that creates the inventory table, with the event-import writes and the sweep record's interval.
2. Ship the request path behind its setting, with the walk as the default until the first complete sweep records an interval.
3. Ship the single traversal and its parity tests. Run the measurement before and after.
4. Judge page-version trust and the native walker on that evidence, and record each verdict in `tasks.md`.
5. Roll back the request path with its setting. Rolling back to file mode ignores the table.

## Open Questions

- The per-call skip uses the path's spelling (`ownership.classify` is `PAGE`), while the importer's unowned pass uses held rows (`importer.py:1436-1444`). A file at a page path with no store row is unlisted for requests today, but the importer judges its rows. This change keeps the request's rule. Should a later change align the two?
- If spike 1 of `move-store-hot-paths-to-rust` stops its group 2, that change removes the companion distribution's release requirements. A native walker would then need to carry them itself.
