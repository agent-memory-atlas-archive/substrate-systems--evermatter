## Context

In store mode the vault store holds every page's bytes, and Markdown files are a projection. Some Markdown files stay outside the store. This design calls them unowned files. `ownership.classify_by_rule` (`src/evermatter/vault_store/ownership.py:124-156`) decides ownership from the path alone, with no I/O. Below the managed root it gives `NONE` to a path with a dot-named component (rule 2), to a Syncthing conflict copy (rule 3), to a collection layer (rule 4) and to a reserved family that the store does not keep (rule 5). Every path outside the managed root is `NONE` (rule 1).

`ownership.owns_folder` (`ownership.py:207-223`) applies the same rules to a folder. A folder is owned when it lies below the managed root, or is that root, and no dot-named component, collection layer or reserved family takes it. It does no I/O. Below a folder that is not owned, nothing is owned. Each collection layer is one top-level folder of the managed root (`collection_profiles.py:31,43`; `collection_store/ownership.py:41-43`).

### The request walk

`find_corpus.corpus_sources` (`src/evermatter/find_corpus.py:614-636`) reads the stored pages in one snapshot query. It then calls `disk_walk(skip=...)` over the caller's whole tree, with `_store_owned_path` (`find_corpus.py:572-579`) as the skip test. `StoreCorpus.other_paths` (`find_corpus.py:476-483`) makes the same walk for every caller of `corpus_paths` (`find_corpus.py:535-569`). The skip test only drops a Markdown entry unstatted. The walk still lists every folder of the tree, owned or not, and its cost grows with the whole tree.

The callers are:

- through `corpus_pages` (`find_corpus.py:639`): `activation.py:79`, `audit.py:2826` and `memory_schema.py:2798`;
- through `corpus_sources`: `audit.py:3375` and `epistemic_graph.py:15790`;
- through `corpus_paths`: `find.py:1187`, `context_catalogue.py:998-1003` and `working_set_index.py:1410-1413` (both with `working_set_index._walk_kb`), `audit.py:3647`, `vault.py:11192`, `semantic_contract.py:6150`, `sidecar_repair.py:210`, `record_governance.py:1505`, `extraction_parts.py:769` and `tui/backend.py:498`.

Two census walks mirror the corpus, so a cached corpus is proved current: `semantic_contract._disk_page_census` (`semantic_contract.py:3255`) and `_build_identity_census` (`semantic_contract.py:6300`). In store mode both list the owned folders by name and skip each stored page's path (`_store_census_owns`, `semantic_contract.py:3569-3579`).

### Three walks, three entry rules

- `find_corpus.walk_md` (`find_corpus.py:775-831`) walks the managed root. Its entry rule is `_classify_walk_entry` (`find_corpus.py:733-761`): the outside-the-managed-root test, the reserved registry, one `lstat` per entry, then `entry_kind` (`find_corpus.py:694-709`) and the name rule `walk_name_admits` (`find_corpus.py:764-772`). The name rule skips `EXCLUDED_DIR_NAMES`, the excluded prefixes and conflict copies. It enters a dot-named folder. `entry_kind` calls `os.path.isjunction` once per entry; that function exists from Python 3.12.
- `vault.walk_vault_md` (`src/evermatter/vault.py:9256-9286`) walks the whole vault. Its entry rule is `_walk_vault_md_entry` (`vault.py:9206-9230`). It refuses a symlink and, on Windows, every reparse point (`vault._is_reparse`, `vault.py:1763-1765`), on every Python version.
- `working_set_index._walk_kb` (`src/evermatter/working_set_index.py:1080-1113`) walks the managed root for the activation index and the context catalogue. It skips dot-named entries and the convention's skip folders. It applies no entry kind: `entry.is_dir()` follows a symlinked folder, and it yields symlinks, hard-linked files, conflict copies and reserved files.

Each walk yields the listed spelling of each entry. `find_corpus.walk_entry_admits` (`find_corpus.py:846-888`) applies a walk's own entry rule to one path's ancestry through memoised listings.

### Unowned Markdown below an owned folder

Inside an owned folder, only rule 2 leaves Markdown that a walk yields. Conflict copies (rule 3) fail every walk's name rule, and reserved families (rule 5) fail every walk's reserved test. The rule-2 class holds:

- a dot-named Markdown file in an owned folder;
- the Markdown below a dot-named folder in an owned folder. The extraction part writer makes most of these: `extraction_parts.folder_for` (`src/evermatter/extraction_parts.py:62-71`) puts parts 2 and on of a Source page `X.md` in `.X.parts/` (`SOURCE_FIELDS`, `extraction_parts.py:59`). A person or another tool can make others.

`make-vault-store-canonical` (tasks.md:33) treats these files as corpus inputs. They stay corpus inputs.

### The importer already keeps rows for them

In store mode the file watcher routes every Markdown event that the store does not own to the importer (`file_watcher._import_target`, `file_watcher.py:1595-1609`). The importer refreshes those files on its store thread (`Importer._refresh_noted`, `vault_store/importer.py:1258-1274`). The refresh commits a `StoreChange` with `refresh=` paths, which queues one `refresh` intent per path in `store_derivation_queue` (`vault_store/write.py:1142-1144`). The derivation drain then writes, per file (`vault_store/derive.py:642-701`):

- a lexical row in the catalogue table `pages`: `path`, `mtime_ns`, `content_hash`, `in_kb` and `in_vault`, for every Markdown file that either walk would yield by path (`lexstore.page_membership`, `lexstore.py:7415-7433`);
- an identity row in `identities` (`memory_refs.replace_identity_row`) with `path` and `source_hash`, for a file that carries an identity.

The importer itself reads exactly this union to judge each unowned file: `_RECORDED_HASHES` (`importer.py:96-100`), through the catalogue's trusted view (`lexstore.lexical_source`, `lexstore.py:1098-1108`), which reads the table whole, whatever the recall policy. Catalogue find already serves these rows in store mode (`find.py:7488-7503`). A failed derivation stays queued and is retried (`derivation.py:842-899`).

The periodic sweep is the backstop: `_sweep_unowned` (`importer.py:1357-1397`) judges every row against the disk, finds files that no row describes, and refreshes both. A sweep that judged every unowned file records its time in `store_meta` under `vault_store_unowned_sweep` (`vault_store/read.py:921-923`), and `read.readiness` reports it (`read.py:895-918`).

### When a watcher runs

`server_runtime._create_file_watcher` (`src/evermatter/server_runtime.py:1739-1756`) builds the watcher with an importer in store mode, unless `EVERMATTER_DISABLE_FILE_WATCHER` is set. The CLI builds none. No configuration under `infra/helm` or `infra/cellctl` sets that variable, so Cloud cells run the watcher as the personal service does. Benchmarks and the test suite set it. The watcher runs its seed pass first (`file_watcher._run_reconcile`, `file_watcher.py:2953-2972`); in store mode that pass is a full store sweep, which settles what changed while no watcher ran. `observing_inbound_recovery_stop` (`file_watcher.py:221-240`) shows the liveness test that a request can make: the dispatch thread, the reconcile thread and the observer alive, and the seed complete and successful.

### The periodic sweep

`file_watcher._sweep_store` (`file_watcher.py:2074-2101`) runs `Importer.sweep` (`importer.py:346-398`) once per reconcile interval. One sweep makes three traversals:

1. `ownership.iter_owned` (`importer.py:365`, `ownership.py:226-302`) walks the owned folders with `entry_kind`, reports each skipped symlink or junction through `on_skip`, and the sweep hashes every page.
2. `_sweep_unowned` calls `lexstore.corpus_paths` (`lexstore.py:7582`). `_walk_entries` (`lexstore.py:9616-9652`) walks the managed root, then the whole vault, with no prune. It stats the projected file of each stored page.
3. `_layer_pages` (`importer.py:1426-1434`) walks each collection layer with `rglob("*")` and keeps `memory_refs.is_scanned_page` paths. `rglob` applies no entry kind test, so it yields symlinked and hard-linked files that the corpus walk refuses.

### Part folders after a page move

When a Source page moves, the writer renames its dot part folder right after the commit. A kill before that rename leaves the folder at the old path, and the projector moves it later (`projector._move_parts`, `vault_store/projector.py:1900-1925`). The projector moves it only to a free name: when a folder already holds the new name, the rename is refused and the old folder stays where it is for good.

### The read recorder

`record_store_reads` (`tests/test_vault_store_graph_readers.py:223`) watches `os.stat`, `os.lstat`, `os.scandir`, the open calls and the held filesystem's calls. It records an event only for an owned page path, so it does not see a walk today.

## Goals / Non-Goals

**Goals**

- With a live watcher, a store-mode request lists no folder that the store owns, except the walk's anchor and the managed root. Its listings and listed entries grow with the unowned part of the vault, not with the tree.
- A request sees the same files as today's walk. The one exception is the delay before a new file below an owned folder appears, which is named and bounded below.
- The census walks take the same rule, so a cached corpus is proved against what the corpus reads.
- One walker serves every corpus caller, and each caller keeps its own name rule.
- The sweep traverses the vault once per run, with the shared entry rule.
- A native walker for the sweep is a later decision with a stated gate.

**Non-Goals**

- File mode. Its walks of `walk_md` and `walk_vault_md`, freshness keys and caches stay as they are. `_walk_kb` changes in both modes (D4).
- A new store table, a front-matter scan or a listing kept between requests. The one stored addition is a field in the sweep's existing `store_meta` record (D6).
- Governance files. `_Governance` and `_access.yaml` stay disk-canonical, and their census walk (`governance/artifact_census.py:449`) does not change.
- Admission. A listed file passes admission before anything parses it, as today (`find_corpus.py:615-619`).

## Decisions

### D1. With a live watcher, a store-mode read prunes at owned folders

A store-mode corpus read serves the rule-2 class from rows (D2) only while this process's file watcher is live. Live means: the watcher has an importer; its seed sweep completed and succeeded; its dispatch thread, reconcile thread and observer are alive; and it has not stopped. `file_watcher` gains one predicate for this, on the pattern of `observing_inbound_recovery_stop`. A read checks it once and keeps the answer for the whole read.

With a live watcher, the read walks the disk with one more test: it does not list a folder that `owns_folder` owns. It lists the walk's anchor and the managed root, though each is owned. The anchor is the walk's root, which every walk lists today without an entry test. The managed root, in a nested vault, is entered only when the anchor's listing yields it and the caller's entry rule answers "dir" for it. Every other folder that the read enters passes the caller's entry rule as a listed directory, as today.

The managed-root listing reaches everything unowned that the walk can reach without rows: its dot-named entries, the entries of a `root` vault outside the managed root, and the collection layers, which are its top-level folders. There are no other start folders. Below an unowned folder nothing is owned, so the read lists it as the caller's walk does.

Without a live watcher, the read walks as today: the CLI, a service with `EVERMATTER_DISABLE_FILE_WATCHER`, a watcher that failed to build or stopped, and the time before the seed sweep completes. A setting returns store-mode reads to today's walk with a live watcher too, as a rollback that needs no deploy.

Alternatives considered:

- **Prune and leave the rule-2 class out.** Rejected. Those files are corpus inputs (`make-vault-store-canonical` tasks.md:33), and a read that drops them changes what find and audit return.
- **A new store table of unowned files.** Rejected. The importer already derives rows for every such file, and the importer's own sweep already judges them.
- **A names-only walk of every owned folder.** Rejected. It lists every folder of the tree, and on a real store-mode vault it was only modestly cheaper than today's walk.

### D2. Rows serve the unowned files below owned folders

With a live watcher, the read takes the rule-2 class from the store snapshot that it already holds. It selects the paths of the importer's union (`_RECORDED_HASHES`: lexical rows with a `content_hash`, and identity rows) and the paths of queued `refresh` intents in `store_derivation_queue`. A queued intent covers a file that the importer committed and the drain has not yet derived, and a failed derivation that waits for its retry.

The query keeps only paths with a dot-named component (`GLOB '*/.*'`). That pattern is a shape prefilter for rule 2's closed form, a superset of it; the read then confirms each path with `ownership.classify_by_rule` and keeps those whose first dot-named component sits in an owned folder. The rule stays in `ownership`. The query is one pass in SQLite over the path index. The read memoises its result per store revision in the process, so requests between two commits run it once.

For each kept path, the read applies the caller's entry rule without listing a folder:

- the caller's name rule to every component below the anchor. `_walk_kb` refuses every dot-named component, so it takes none of these paths;
- the reserved test to the path;
- one `lstat` of the file, judged by the caller's kind test, and one `lstat` of each folder between the managed root and the file, judged as a directory. The read memoises each folder's answer, so a folder shared by many files is stated once per read.

A path whose file is gone fails its `lstat` and is not listed. The read then reads each listed file from the disk, as today. The rows decide only which files exist; the bytes always come from the disk.

The census walks take the same rule (D3).

**Freshness.** Contents and deletions stay as fresh as today: the read stats and reads each file on every request. A new file, and the new path of a renamed one, appear once the importer commits its refresh. That delay is the watcher's event latency: its debounce, then the importer's settle. Until then, a reader sees the vault as it was before the file appeared: find, activation and audit do not return it, and audit counts no link to it as resolved. Nothing reports it as missing. When the watcher misses an event, the next sweep finds the file, at most one reconcile interval later. Store status shows when that sweep ran (D6).

**Case spelling.** A row holds the spelling that the importer saw: the event's path or the sweep's listing, which is the disk's. After a person changes a folder's letter case on a case-folding filesystem, the old spelling still passes its `lstat` until the importer refreshes the new one. In that window the read lists the file under the old spelling.

**Part folders after a page move.** The three cases of `projector._move_parts` read as follows:

1. The writer renames the folder right after its commit. Between the commit and the rename, the rows and the disk both hold the old part paths, and the read lists them there, as today's walk does. After the rename, the old paths fail their `lstat` at once. The new paths appear once the importer refreshes them, from the watcher's events for the moved files or from the next sweep. In that window a reader finds the Source page without its later parts.
2. A kill before the rename leaves the folder at the old path. The read lists the parts at the old path, as today's walk does, until the projector moves the folder; then case 1 applies.
3. When the new name is taken, the folder stays at the old path for good. The read lists its parts there, as today's walk does, and lists the files of the folder that holds the new name from their own rows. `extraction_parts.sweep` reports the parts whose Source page is no longer beside them, as today.

**Symlinked and hard-linked unowned files.** The importer judges an unowned file present only when the shared entry rule admits it, for an event and in the sweep (D5). The request's own `lstat` still refuses such a file when its rows lag.

### D3. The census walks mirror the read

`_disk_page_census` and `_build_identity_census` take D1 and D2's rule. With a live watcher they list the anchor and the managed root, do not list an owned folder, and take the rule-2 class from the same memoised rows, with the same `lstat`s. Each census keeps its own entry rule: `_build_identity_census` still refuses the whole census when a listed entry or a row-served path's file or folder is an alias. A new row moves the store revision, which the census already holds for the stored pages, so a corpus that a new row changes fails its proof.

What changes: a census with a live watcher no longer meets an alias folder deep inside an owned folder when no row-served path lies below it. The sweep's owned walk still meets it and reports it through `on_skip`, as today. Without a live watcher both census walks list as today.

### D4. One walker serves every corpus caller

`find_corpus` gains one walker. It takes an anchor, an entry rule that answers "dir", "md" or nothing for one entry (the protocol that `walk_entry_admits` already reads), an optional prune test and the row-served paths of D2. `walk_md`, `walk_vault_md` and `_walk_kb` become that walker with their own entry rules.

An entry rule is three parts, which each caller composes:

- its name rule. `walk_md` keeps `walk_name_admits`, with `EXCLUDED_DIR_NAMES`, the excluded prefixes and the conflict-copy test. `_walk_kb` keeps its own rule: it skips dot-named entries and the convention's skip folders, and it gains the conflict-copy test. `walk_vault_md` keeps its own;
- the reserved test;
- the kind test. `walk_md` and `_walk_kb` take `entry_kind`'s answer. `walk_vault_md` keeps its reparse-point rule.

No caller adopts `_classify_walk_entry` whole, because it carries `walk_md`'s name rule, which enters dot-named folders.

**Kind test cost.** The walker reads an entry's type from the listing: `DirEntry.is_symlink()`, `DirEntry.is_dir(follow_symlinks=False)` and, where it exists, `DirEntry.is_junction()`. It calls `lstat` only for a file, for its link count. On Windows a listing withholds the link count, so the file needs that call there too, as today. `DirEntry.is_junction()` exists from Python 3.12 and answers from the listing, so it replaces the per-entry `os.path.isjunction` call. Python 3.11 has neither: on 3.11 `walk_md` and `_walk_kb` enter a junction, as `walk_md` does today, and `walk_vault_md` still refuses it by its reparse attribute. The `windows-held-filesystem` CI job runs the junction case and expects that behaviour for its interpreter.

**`_walk_kb` takes the shared reserved and kind tests.** `_kb_walk_member` (`working_set_index.py:1061-1077`) gains the conflict-copy and reserved tests, so a stored page is listed as its file would be. This fixes old debt in both modes. The activation index and the context catalogue stop following a symlinked folder, which can lead outside the vault. They stop listing symlinked files, hard-linked files, conflict copies and reserved files, which find and audit already leave out.

### D5. The sweep traverses the vault once, with the shared rule

One traversal of the vault replaces the sweep's three traversals. It lists each folder at most once and yields two sets:

- the owned files, equal to what `iter_owned` yields, with its `on_skip` reports;
- the unowned files whose rows the sweep checks: the Markdown that the shared walker yields over the managed root and the vault, and each layer's `is_scanned_page` paths, without the held paths.

The sweep must hash every owned page, so it still lists every owned folder. For unowned discovery it uses D4's walker rules, so `_layer_pages`' rule-less `rglob` goes. It never stats the projected file of a stored page outside the owned pass.

**What changes for the importer.** The sweep no longer finds a symlinked or hard-linked unowned file, and it judges a row whose file the shared rule refuses as a file that is gone. An event for such a file is judged the same way. Its lexical and identity rows leave at the next event or sweep. Catalogue find and memory references then refuse such a file, as the walk-based corpus already does.

The sweep report gains the traversal's wall time and process CPU beside hashing and import, so later work can see which part holds the sweep's time. It also counts the unowned files that the sweep found with no row and no queued intent, which are the watcher's missed events (D6).

`move-store-hot-paths-to-rust` task 3.4 moves the sweep's hashing walk into a low-priority child and imports its findings in the serving process. The single traversal contains that hashing walk. This change does not change 3.4's child: if 3.4 lands first, the traversal runs where 3.4 runs the hashing walk. `move-store-writer-out-of-process` moves the writer, not the importer or its sweep, so it does not decide where the traversal runs.

**A native walker for the sweep is its own later decision.** This change builds none. A later change may propose one only when it beats the same-shape Python traversal by a stated margin:

- The fixture holds 50,000 pages over at least 5,000 folders, built by the synthetic vault generator that `latency-measurements.yml` uses, with its folder fan-out stated. `scripts/latency_curve.py`'s default sizes stop at 5,000 pages. The store-mode work in `make-vault-store-canonical` already measures generated vaults of 20,000 pages, and a walker that wins only below that size buys nothing.
- The fixture runs on a CI runner, five repeats per arm, interleaved.
- The native traversal's median wall time is at most half the Python traversal's, and its slowest repeat beats the Python traversal's fastest.
- The same run shows that the traversal, not hashing or import, holds most of the sweep's time.

`move-store-hot-paths-to-rust`'s stop rule does not decide this walker: it stops other in-process native stages only when spike 1's native ratio is above 0.7. A later proposal states its own answer to that change's outcome.

### D6. Status says how the read was served, with an as-of time

Store status gains one line about the rule-2 class. It describes the process that answers it, because the rule depends on that process's watcher: whether its reads serve the class from rows or walk, the time since which the watcher has been live, the time of the last full unowned sweep (`vault_store_unowned_sweep`'s `at`), and the last sweep's count of missed events with that sweep's time. Each value shows `unknown` before its first measurement, never 0. A process without a live watcher, such as the CLI, shows that its reads walk and gives no watcher time; the sweep values still come from the store. The missed-event count joins the fields of the sweep's existing `vault_store_unowned_sweep` record, which writing moves no revision; no table changes.

### D7. Proof

The workflow that this change alters is a store-mode corpus read. The highest-level check is a find on a store-mode vault with a live watcher, whose listings, listed entries and stats the recorder counts, with results equal to today's.

- **Operation counts gate CI.** `record_store_reads` gains `listings`, `entries` and `stats` events for every folder and path inside the vault, whatever the owner. `entries` counts the entries that each listing returns, so a large listed folder shows. Request tests count all three at two vault sizes with the same unowned files. Times never gate CI, as `find-recall-efficiency` requires ("Structural Scaling Is The CI Gate").
- **Parity.** For each caller in Context, a test compares the store-mode listing, with a live watcher and without one, with today's walk minus the store-owned paths. The fixture covers both managed-root layouts, collection layers, a part folder with a surplus part, an orphan part folder, a dot-named file and a hand-made dot-named folder in an owned folder, a raw-marked Source, reserved families, a symlinked folder, a symlinked file, a case-variant folder spelling, a conflict copy and a hard link. The junction and reparse-point cases run in the `windows-held-filesystem` CI job.
- **Freshness.** A test with a live watcher creates, edits, renames and deletes a dot-named file below an owned folder, and checks what a read returns before and after the importer commits. A test moves a Source page and checks each case of `_move_parts`.
- **Timings.** `latency-measurements.yml` gains a non-gating store-mode trend for find and the sweep on the synthetic vault. Measured numbers stay in the owner's private evidence.

## Risks / Trade-offs

- **A new file below an owned folder appears after the watcher's latency.** Today a read finds it at once. The delay is the debounce and the importer's settle; a missed event waits for the next sweep. Status shows the sweep's time and its count of missed events, so a watcher that misses events shows.
- **The rows must hold every such file.** A derivation that keeps failing leaves its intent queued, so the read still lists the path. A file whose path the lexical and identity rules both refuse has no row; neither walk yields it either. The parity test with a live watcher fails if a class falls through.
- **A part folder's new path lags after a move** (D2, case 1). A reader meanwhile finds the Source page without its later parts.
- **Rows lag a letter-case change** on a case-folding filesystem until the importer refreshes the new spelling.
- **The importer drops rows for symlinked and hard-linked unowned files** (D5). Catalogue find and memory references lose those files, which find and audit already refuse.
- **The census no longer meets a deep alias folder in an owned folder** (D3). The sweep's owned walk still reports it.
- **`_walk_kb` drops entries in file mode too** (D4). The activation index and context catalogue lose symlinked, hard-linked, conflict-copy and reserved entries. Find never listed them.
- **Parity drift.** A later change to `owns_folder` that owns a folder holding walkable Markdown, or to the importer's row rules, changes what a read lists. The parity test fails on either.
- **Scale.** With a live watcher a request lists the anchor, the managed root and the unowned subtrees, and no owned folder. It runs one indexed query per store revision for the row-served paths, and one `lstat` per row-served file and per distinct folder above them. These grow with the rule-2 class, not with the tree. The sweep remains one pass over the tree per interval, off the request path. Its hashing of every page per run is old debt that this change only attributes.

## Migration Plan

1. Ship the shared walker, `_walk_kb`'s entry rule and the parity tests, with store-mode reads still walking the whole tree. No live-watcher rule yet.
2. Ship the single sweep traversal with the shared rule, its report fields and the missed-event count. The importer then holds rows that mirror the shared rule, which step 3 reads.
3. Ship the live-watcher predicate, the pruned read, the row-served class, the census rule, the status line and the count tests, with the rollback setting.
4. Add the store-mode trend to `latency-measurements.yml`.

No stored data changes, so rollback to file mode needs nothing.

## Open Questions

- The writer that renames a part folder knows the moved part paths and could note them for refresh in the same operation, which would close case 1's lag. This design leaves the lag to the watcher. Deferred.
- A CLI process walks as today even while the service's watcher is live, because it cannot see another process's watcher. A liveness record in the store could let it use the rows. Deferred.
- The request skip uses the path's spelling (`ownership.classify` is `PAGE`), while the importer's unowned pass uses held rows (`importer.py:1436-1444`). A file at a page path with no store row is unlisted for requests today, but the importer judges its rows. This change keeps the request's rule.
