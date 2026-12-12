## Context

In store mode the vault store holds every page's bytes, and Markdown files are a projection. Some Markdown files stay outside the store. This design calls them unowned files. `ownership.classify_by_rule` (`src/evermatter/vault_store/ownership.py:124-156`) decides ownership from the path alone, with no I/O. Below the managed root it gives `NONE` to a path with a dot-named component (rule 2), to a Syncthing conflict copy (rule 3), to a collection layer (rule 4) and to a reserved family that the store does not keep (rule 5). Every path outside the managed root is `NONE` (rule 1).

`ownership.owns_folder` (`ownership.py:207-223`) applies the same rules to a folder. A folder is owned when it lies below the managed root, or is that root, and no dot-named component, collection layer or reserved family takes it. It does no I/O. Below a folder that is not owned, nothing is owned. Each collection layer is one top-level folder of the managed root (`collection_profiles.py:31,43`; `collection_store/ownership.py:41-43`). The layers' names are fixed in code (`RECORDS_PROFILE` and `PLANNING_PROFILE`, `collection_profiles.py:29-50`), which is old debt under the vocabulary rule. This change reads the layers only through `collection_store.ownership.layer_folders()` and adds no copy of their names.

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

### The importer's rows do not hold every such file

In store mode the file watcher routes every Markdown event that the store does not own to the importer (`file_watcher._import_target`, `file_watcher.py:1595-1609`). The importer refreshes those files on its store thread (`Importer._refresh_noted`, `vault_store/importer.py:1258-1274`). The refresh commits a `StoreChange` with `refresh=` paths, which queues one `refresh` intent per path in `store_derivation_queue` and moves the store revision (`vault_store/write.py:1142-1163`). The derivation drain then writes, per file (`vault_store/derive.py:642-701`):

- a lexical row in the catalogue table `pages`, for a Markdown file that either walk would yield by path (`lexstore.page_membership`, `lexstore.py:7415-7433`) and that recall policy admits (`lexstore.page_rows`, `lexstore.py:7321-7322`). Its `content_hash` is null when the bytes do not parse, as for a file that is not UTF-8;
- an identity row in `identities`, only for a page that the reference scan reads and whose bytes are UTF-8 text (`memory_refs.identity_row`, `memory_refs.py:2478-2487`).

The importer judges each unowned file against `_RECORDED_HASHES` (`importer.py:96-100`): lexical rows with a non-null `content_hash`, and identity rows. Catalogue find serves the lexical rows in store mode (`find.py:7488-7503`). These rows do not hold every Markdown file that today's walk yields:

- a file that is not UTF-8 has a lexical row with a null hash, which `_RECORDED_HASHES` leaves out, and no identity row;
- a file that access policy keeps out of the index, or a structured alias that recall policy refuses, has no lexical row (`recall_policy.admits_markdown_content`, `recall_policy.py:209-226`);
- a file that cannot be read has no row: `read.page_source` returns None on any `OSError` (`vault_store/read.py:1741-1746`), and the drain then deletes the path's rows (`derive.py:651-662`). An event whose file `Importer._observe` cannot read is recorded as unjudged and never noted for refresh (`importer.py:478-482`);
- the sweep's discovery walk, `lexstore.corpus_paths` through `_walk_entries` (`lexstore.py:9634-9643`), drops every file that is not a recall candidate, so it never finds the files above.

Today's walk yields all of them, and audit counts every listed path as a link target before it reads the file (`audit.py:3375-3392`). `make-vault-store-canonical` keeps a non-UTF-8 or unreadable file as a link target too.

The periodic sweep is the backstop: `_sweep_unowned` (`importer.py:1357-1397`) judges every row against the disk, finds files that no row describes, and refreshes both. A file that stays rowless after its refresh is held in the importer's memory by its hash (`Importer._rowless`, `importer.py:1455-1459`), so the sweep does not refresh it again, but every new process finds it rowless once more. A sweep that judged every unowned file records its time in `store_meta` under `vault_store_unowned_sweep` (`vault_store/read.py:921-923`), and `read.readiness` reports it (`read.py:895-918`). A file left unjudged keeps the older record (`importer.py:391-395`).

### Case spelling

`held_fs.vault_name_key` (`held_fs.py:58-66`) makes two names that differ only by case or Unicode form one vault name. `projector.observe` refuses to judge a path whose spelling differs from the disk's only by case (`vault_store/projector.py:1614-1628`), so `_sweep_unowned` leaves such a row unjudged at every sweep. On a case-folding filesystem (NTFS, APFS) an `lstat` of the old spelling still succeeds.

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
- A front-matter scan or a listing kept between requests. The stored additions are the presence side table (D2) and the serving process's `vault_store_reads` record in `store_meta` (D6); neither needs a schema revision.
- Governance files. `_Governance` and `_access.yaml` stay disk-canonical, and their census walk (`governance/artifact_census.py:449`) does not change.
- Admission. A listed file passes admission before anything parses it, as today (`find_corpus.py:615-619`).

## Decisions

### D1. With a live watcher, a store-mode read prunes at owned folders

A store-mode corpus read serves the rule-2 class from presence rows (D2) only while this process's file watcher is live. Live means all of these:

- the watcher has an importer;
- its seed sweep completed and succeeded;
- its dispatch thread, reconcile thread and observer are alive, and it has not stopped;
- the last whole periodic sweep since the seed counted no missed event (D5), or no periodic sweep has completed since the seed.

The last condition makes "live" mean that events arrive, not only that threads run. A watcher that keeps its threads but drops events falls back to walking by itself: a WSL drvfs mount edited from Windows, a network share, or a Windows change buffer that overflows. It stays on the walk until a whole sweep counts no missed event. The watcher keeps that count in memory from its own sweep, so the predicate does no I/O. The seed sweep's count does not decide liveness: it settles what changed while no watcher ran.

`file_watcher` gains one predicate for this, on the pattern of `observing_inbound_recovery_stop` (`file_watcher.py:221-240`). A read checks it once and keeps the answer for the whole read.

With a live watcher, the read walks the disk with one more test: it does not list a folder that `owns_folder` owns. It lists the walk's anchor and the managed root, though `owns_folder` answers true for each (`ownership.py:216-221` for the managed root). The anchor is the walk's root, which every walk lists today without an entry test. The managed root, in a nested vault, is entered only when the anchor's listing yields it and the caller's entry rule answers "dir" for it. Every other folder that the read enters passes the caller's entry rule as a listed directory, as today.

The managed-root listing reaches everything unowned that the walk can reach without rows: its dot-named entries, the entries of a `root` vault outside the managed root, and the collection layers, which are its top-level folders. There are no other start folders. Below an unowned folder nothing is owned, so the read lists it as the caller's walk does.

Without a live watcher, the read walks as today: the CLI, a service with `EVERMATTER_DISABLE_FILE_WATCHER`, a watcher that failed to build, stopped or missed events, and the time before the seed sweep completes. A setting returns store-mode reads to today's walk with a live watcher too, as a rollback that needs no deploy.

Alternatives considered:

- **Prune and leave the rule-2 class out.** Rejected. Those files are corpus inputs (`make-vault-store-canonical` tasks.md:33), and a read that drops them changes what find and audit return.
- **Serve the class from the lexical rows, selected without the hash filter.** Rejected. It holds a non-UTF-8 file, but not a file that access policy keeps out of the index nor one that was never readable, and writing a lexical row for those would put them into catalogue find.
- **Keep the class in the importer's memory.** Rejected. The census proves a cached corpus by the store revision, and an in-memory set has none; a restart would also lose it until the seed sweep ends.
- **A names-only walk of every owned folder.** Rejected. It lists every folder of the tree, and on a real store-mode vault it was only modestly cheaper than today's walk.

### D2. Presence rows serve the unowned files below owned folders

**The class.** A row-served path is an unowned Markdown path whose first dot-named component sits in an owned folder other than the managed root. `ownership.classify_by_rule` and `owns_folder` decide it from the path alone, so the rule stays in `ownership`. A dot-named entry of the managed root is not row-served: the read lists the managed root (D1).

**Presence rows.** The store gains one side table, `store_unowned_presence(path)`, on the pattern of `store_path_keys` (`collection_store/schema.py:1607-1615`): no schema revision, no column joins another table, and a release without it reads and writes as before. It holds one row for each path of the class whose file an `lstat` shows as a regular file that is not a reparse point, whatever its bytes, its link count and its name. Each reader applies its own name, reserved and link-count tests (below), so the rows hold the union of what any walk or census admits. A non-UTF-8 file, a file that cannot be read and a file that access policy keeps out of the index each get a row.

The importer writes and removes presence rows, never the derivation drain:

- For a path of the class that an event or the sweep names, the importer makes one `lstat` before it reads the bytes. A regular file gets its row, in the same commit that queues the path's refresh intent; that commit moves the store revision. The row does not wait for the drain, so a failed or retried derivation never hides the file.
- A file whose bytes the importer cannot read still gets its row, and the importer notes it for refresh. Its content rows follow today's rules.
- The importer removes the row only when the `lstat` reports the file gone (`ENOENT`, `ENOTDIR`) or no longer a regular file, or when a whole sweep did not list the path (D5). Any other `lstat` failure, and any read failure, leaves the row as it is. A transient failure never removes a path's presence.

The seed sweep fills the table after an upgrade, and refills it after a release without it ran, before the watcher counts as live. A rollback to a release without the table needs nothing.

**The read.** With a live watcher, the read selects every presence row from the store snapshot that it already holds, and keeps the paths below its anchor whose dot-named component does not sit in a folder that it lists. The table holds only the class, so the query reads the table whole, and its cost grows with the class, not with the tree. The read memoises the result per store revision, so requests between two commits run it once. The memo holds one entry per vault, for the latest revision. A process that serves many vaults, as on Cloud, keeps the memo in a bounded least-recently-used map of vaults.

For each kept path, the read applies the caller's entry rule without listing a folder:

- the caller's name rule to every component below the anchor. `_walk_kb` refuses every dot-named component, so it takes none of these paths;
- the reserved test to the path;
- one `lstat` of the file, judged by the caller's kind test, and one `lstat` of each folder from the first folder below the anchor down to the file, judged as a directory. When the anchor is the vault root, that chain includes the managed root, which the caller's rule judges as `walk_vault_md` judges it: a symlinked managed root, or on Windows a reparse-point managed root, refuses every row-served path below it. The read memoises each folder's answer, so a folder shared by many files is stated once per read.

A path whose file is gone fails its `lstat` and is not listed. The read then reads each listed file from the disk, as today. The rows decide only which files exist; the bytes always come from the disk.

**Confirming the spelling.** The read keeps each listed file's `(st_dev, st_ino)` from its `lstat`. When two row-served paths give one identity, they are one file under two spellings, or two hard links. The read then drops both paths and lists their topmost dot-named folder with the caller's entry rule, which yields what the caller's walk yields in either case: the disk's spelling, or each hard link that the caller admits. A file whose `lstat` reports no identity (`st_ino` 0) makes the read list its dot-named folder the same way.

The census walks take the same rule (D3).

**Freshness.** Contents and deletions stay as fresh as today: the read stats and reads each file on every request. A new file, and the new path of a renamed one, appear once the importer commits its presence row. That delay is the watcher's event latency: its debounce, then the importer's settle. Until then, a reader sees the vault as it was before the file appeared: find, activation and audit do not return it, and audit counts no link to it as resolved. Nothing reports it as missing. When the watcher misses an event, the next sweep finds the file, at most one reconcile interval later, counts it, and returns reads to the walk until a whole sweep counts none (D1). Store status shows when that sweep ran and what it counted (D6).

**Case spelling.** A row holds the spelling that the importer saw: the event's path or the sweep's listing. After a person changes a dot-named folder's letter case on a case-folding filesystem, the importer writes rows for the new spelling from the rename's events, and the old spelling's rows stay until the next sweep removes them (D5). In that window both spellings pass their `lstat`, the identity check above finds them, and the read lists the folder and its files under the disk's spelling. When the watcher missed the new spelling's events, only the old spelling has a row, and the read lists the files under it until the next sweep. That sweep counts the missed events, so reads walk until a whole sweep counts none (D1).

**Part folders after a page move.** The three cases of `projector._move_parts` read as follows:

1. The writer renames the folder right after its commit. Between the commit and the rename, the rows and the disk both hold the old part paths, and the read lists them there, as today's walk does. After the rename, the old paths fail their `lstat` at once. The new paths appear once the importer records their presence, from the watcher's events for the moved files or from the next sweep. In that window a reader finds the Source page without its later parts.
2. A kill before the rename leaves the folder at the old path. The read lists the parts at the old path, as today's walk does, until the projector moves the folder; then case 1 applies.
3. When the new name is taken, the folder stays at the old path for good. The read lists its parts there, as today's walk does, and lists the files of the folder that holds the new name from their own rows. `extraction_parts.sweep` reports the parts whose Source page is no longer beside them, as today.

**Symlinked and hard-linked unowned files.** A symlinked file has no presence row, and its `lstat` refuses it when a row lags. A hard-linked file keeps its presence row, so the identity census still reads it (D3); every other reader's `lstat` refuses it by its link count. The importer keeps no lexical or identity row for either (D5).

### D3. The census walks mirror the read

`_disk_page_census` and `_build_identity_census` take D1 and D2's rule. With a live watcher they list the anchor and the managed root, do not list an owned folder, and take the row-served paths from the same memoised presence rows, with the same `lstat`s and the same spelling check. A new presence row is written in a commit that moves the store revision, which the census already holds for the stored pages, so a corpus that a new row changes fails its proof.

Each census keeps its own entry rule for every path that it lists or takes from the rows. The presence rows hold every regular file of the class, whatever its bytes, link count or name (D2), so the rows narrow no census's rule:

- `_build_identity_census` (`semantic_contract.py:6319-6400`) applies no link-count test, so it still reads a hard-linked row-served file. It still fails closed on a row-served file that it cannot read or decode, and it still refuses the whole census when a listed entry, a row-served path's folder or the managed root is an alias.
- `_disk_page_census` (`semantic_contract.py:3255`) mirrors both walks with a strict pass, like the identity census, and a loose pass, like `walk_vault_md`. It applies each pass's rule to the row-served paths in the same way.

What changes: with a live watcher, a census no longer meets an alias inside an owned folder unless it lies above a row-served path. That covers an alias folder with no row-served path below it, and a symlinked Markdown file in the class, which has no presence row; today `_build_identity_census` refuses the whole census on either. The sweep's owned walk still meets an alias folder and reports it through `on_skip`, as today. Without a live watcher both census walks list as today.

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
- the unowned files whose rows the sweep checks: the Markdown that the shared walker yields over the managed root and the vault, and each layer's `is_scanned_page` paths, without the held paths. The presence class (D2) is the part of this set whose first dot-named component sits in an owned folder other than the managed root.

The sweep must hash every owned page, so it still lists every owned folder. For unowned discovery it uses D4's walker rules, so `_layer_pages`' rule-less `rglob` goes. It never stats the projected file of a stored page outside the owned pass.

**The discovery filter.** The sweep's unowned set is what the shared walker's entry rule admits, and nothing else filters it. It no longer drops a file that is not a recall candidate, as `_walk_entries` does today (`lexstore.py:9634-9643`). So the sweep finds a file that access policy keeps out of the index, and writes its presence row. Such a file gets no lexical row; the importer refreshes it once per bytes, as `Importer._rowless` does today, and does not refresh it again at each sweep.

**Presence in the sweep.** The sweep judges presence from its listing and one `lstat`, never from the file's bytes:

1. A file of the class that the traversal yields with no presence row gets one, in the importer's next commit.
2. A presence row whose path the traversal did not yield loses its row, when the traversal read every folder above that path. The sweep also removes that path's lexical and identity rows, without reading the path. This removes a case-variant spelling, which `projector.observe` refuses to judge (Context), so the old spelling no longer stays unjudged and no longer keeps `vault_store_unowned_sweep` at an older time.
3. A row below a folder that the traversal could not read stays as it is, as `_below_any` keeps owned paths today (`importer.py:385`, `importer.py:1475-1477`).

**What changes for the importer.** The sweep no longer finds a symlinked or hard-linked unowned file for its lexical and identity rows, and it judges such a row as a file that is gone. An event for such a file is judged the same way. Its lexical and identity rows leave at the next event or sweep. Catalogue find and memory references then refuse such a file, as the walk-based corpus already does. A hard-linked file of the class keeps its presence row (D2).

**Missed events.** A missed event is a file of the class that the sweep lists with no presence row. The sweep reads the presence rows after its traversal. It does not count a file that it listed less than one watcher latency (debounce and settle) before that read, because the file's event may still be in flight. The count is therefore a lower bound, and the report says so. The sweep writes the file's presence row, so the next sweep does not count it again. A file that never gets a lexical or identity row has a presence row, so it is never counted as missed. The count is the sweep's only judgement of the watcher; it never refreshes or removes anything by itself.

The sweep report gains the traversal's wall time and process CPU beside hashing and import, so later work can see which part holds the sweep's time. It also gives the missed-event count, and whether the traversal read every folder. A sweep whose traversal read every folder is a whole sweep, and only a whole sweep's count decides liveness (D1) and reaches status (D6).

`move-store-hot-paths-to-rust` task 3.4 moves the sweep's hashing walk into a low-priority child and imports its findings in the serving process. The single traversal contains that hashing walk. This change does not change 3.4's child: if 3.4 lands first, the traversal runs where 3.4 runs the hashing walk. `move-store-writer-out-of-process` moves the writer, not the importer or its sweep, so it does not decide where the traversal runs.

**A native walker for the sweep is its own later decision.** This change builds none. A later change may propose one only when it beats the same-shape Python traversal by a stated margin:

- The fixture holds 50,000 pages over at least 5,000 folders, built by the synthetic vault generator that `latency-measurements.yml` uses, with its folder fan-out stated. `scripts/latency_curve.py`'s default sizes stop at 5,000 pages. The store-mode work in `make-vault-store-canonical` already measures generated vaults of 20,000 pages, and a walker that wins only below that size buys nothing.
- The fixture runs on a CI runner, five repeats per arm, interleaved.
- The native traversal's median wall time is at most half the Python traversal's, and its slowest repeat beats the Python traversal's fastest.
- The same run shows that the traversal, not hashing or import, holds most of the sweep's time.

`move-store-hot-paths-to-rust`'s stop rule does not decide this walker: it stops other in-process native stages only when spike 1's native ratio is above 0.7. A later proposal states its own answer to that change's outcome.

### D6. Status says how the serving process reads, with an as-of time

Store status gains one line about the presence class. It names the serving process's state, not the state of the process that runs the status command, because only the serving process runs the watcher. The serving process writes one `store_meta` record, `vault_store_reads`, which no revision tracks, as `_record_unowned_sweep` writes its record (`importer.py:1399-1424`). It writes the record when its watcher becomes live or stops being live, and after each whole sweep. The record holds:

- whether that process's reads serve the class from presence rows or walk for it;
- the time since which its watcher has been live;
- its last whole sweep's missed-event count, and that sweep's time;
- the time that the process wrote the record.

Status shows each value with its as-of time, and the time of the last full unowned sweep (`vault_store_unowned_sweep`'s `at`). Each value shows `unknown` before its first measurement, never 0. A process that stops without writing leaves its last record; status shows that record's as-of time, so a stale record shows as stale. A status command from the CLI shows the serving process's record, and states that the CLI's own reads walk. It never reports its own walk as the vault's read state. No table changes.

### D7. Proof

The workflow that this change alters is a store-mode corpus read. The highest-level check is a find on a store-mode vault with a live watcher, whose listings, listed entries and stats the recorder counts, with results equal to today's.

- **Operation counts gate CI.** `record_store_reads` gains `listings`, `entries` and `stats` events for every folder and path inside the vault, whatever the owner. `entries` counts the entries that each listing returns, so a large listed folder shows. Request tests count all three at two vault sizes with the same unowned files. Times never gate CI, as `find-recall-efficiency` requires ("Structural Scaling Is The CI Gate").
- **Parity.** For each caller in Context, a test compares the store-mode listing, with a live watcher and without one, with today's walk minus the store-owned paths. The fixture covers both managed-root layouts, collection layers, a part folder with a surplus part, an orphan part folder, a dot-named file and a hand-made dot-named folder in an owned folder, a raw-marked Source, reserved families, a symlinked folder, a symlinked file, a case-variant folder spelling, a conflict copy and a hard link. It also holds a non-UTF-8 file, an unreadable file and a file that access policy keeps out of the index, each in a dot-named folder below an owned folder; the audit's link targets include all three. The junction, reparse-point and case-variant cases run in the `windows-held-filesystem` CI job, on a case-folding filesystem. There the case-variant test renames a dot-named folder by letter case and checks that a read lists its files once, under the disk's spelling, and that the next sweep removes the old spelling's rows and records a whole sweep.
- **Freshness.** A test with a live watcher creates, edits, renames and deletes a dot-named file below an owned folder, and checks what a read returns before and after the importer commits. A test moves a Source page and checks each case of `_move_parts`. A test makes a file of the class unreadable after the importer recorded it, and checks that its presence row stays and the read still lists it.
- **Liveness.** A test drops the watcher's events, creates a file of the class, and checks that the next whole sweep counts it, that reads then walk, and that a later whole sweep with no missed event makes the watcher live again. A test runs two sweeps over a vault with a non-UTF-8 and an unindexable file of the class, and checks that neither sweep counts them as missed.
- **Timings.** `latency-measurements.yml` gains a non-gating store-mode trend for find and the sweep on the synthetic vault. Measured numbers stay in the owner's private evidence.

## Risks / Trade-offs

- **A new file below an owned folder appears after the watcher's latency.** Today a read finds it at once. The delay is the debounce and the importer's settle; a missed event waits for the next sweep. A whole sweep that counts a missed event returns reads to the walk until a whole sweep counts none (D1), so a watcher that drops events stops serving rows by itself. On such a watcher a new file can still stay unlisted for up to one reconcile interval, until the sweep that counts it.
- **The presence rows must hold every such file.** The importer writes a presence row from an `lstat`, whatever the file's bytes, before any derivation, and only a gone file, a link or a whole sweep removes it (D2). A failed read or derivation leaves it. The parity fixture's non-UTF-8, unreadable and unindexable files fail the test with a live watcher if a kind of file falls through.
- **The presence table is a new stored state.** It holds only paths, is filled by the seed sweep, and needs no schema revision. A release without it ignores it; the next seed sweep corrects rows that went stale meanwhile.
- **A part folder's new path lags after a move** (D2, case 1). A reader meanwhile finds the Source page without its later parts.
- **A letter-case change can show the old spelling** on a case-folding filesystem, but only when the watcher missed the new spelling's events. The next sweep removes the old rows and counts the missed events (D2, D5).
- **The importer drops lexical and identity rows for symlinked and hard-linked unowned files** (D5). Catalogue find and memory references lose those files, which find and audit already refuse.
- **The census no longer meets a deep alias in an owned folder** (D3): an alias folder with no row-served path below it, or a symlinked file of the class. The sweep's owned walk still reports an alias folder.
- **`_walk_kb` drops entries in file mode too** (D4). The activation index and context catalogue lose symlinked, hard-linked, conflict-copy and reserved entries. Find never listed them.
- **Parity drift.** A later change to `owns_folder` that owns a folder holding walkable Markdown, or to the importer's presence rule, changes what a read lists. The parity test fails on either.
- **Scale.** With a live watcher a request lists the anchor, the managed root and the unowned subtrees, and no owned folder. It reads the presence table whole once per store revision, and one `lstat` per row-served file and per distinct folder above them. These grow with the rule-2 class, not with the tree. The per-revision memo holds one entry per vault, in a bounded map where one process serves many vaults. The sweep remains one pass over the tree per interval, off the request path. Its hashing of every page per run is old debt that this change only attributes.

## Migration Plan

1. Ship the shared walker, `_walk_kb`'s entry rule and the parity tests, with store-mode reads still walking the whole tree. No live-watcher rule yet.
2. Ship the single sweep traversal with the shared rule, the presence table and its rows, the report fields and the missed-event count. The importer then holds presence rows for the whole class, which step 3 reads.
3. Ship the live-watcher predicate, the pruned read, the row-served class, the census rule, the status line and the count tests, with the rollback setting.
4. Add the store-mode trend to `latency-measurements.yml`.

The presence table is a side table that no release before it reads, so rollback, to an earlier release or to file mode, needs nothing.

## Open Questions

- The writer that renames a part folder knows the moved part paths and could note them for refresh in the same operation, which would close case 1's lag. This design leaves the lag to the watcher. Deferred.
- A CLI process walks as today even while the service's watcher is live. The serving process's `vault_store_reads` record (D6) is a report, not a proof of liveness: a process that dies leaves it behind. Letting the CLI use the rows needs such a proof. Deferred.
- The request skip uses the path's spelling (`ownership.classify` is `PAGE`), while the importer's unowned pass uses held rows (`importer.py:1436-1444`). A file at a page path with no store row is unlisted for requests today, but the importer judges its rows. This change keeps the request's rule.
