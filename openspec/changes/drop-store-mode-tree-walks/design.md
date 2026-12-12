## Context

In store mode the vault store holds every page's bytes, and Markdown files are a projection. Some Markdown files stay outside the store. This design calls them unowned files. `ownership.classify_by_rule` (`src/evermatter/vault_store/ownership.py:124-156`) decides ownership from the path alone, with no I/O. Below the managed root it gives `NONE` to a path with a dot-named component (rule 2), to a Syncthing conflict copy (rule 3), to a collection layer (rule 4) and to a reserved family that the store does not keep (rule 5). Every path outside the managed root is `NONE` (rule 1).

`ownership.owns_folder` (`ownership.py:207-223`) applies the same rules to a folder. A folder is owned when it lies below the managed root, or is that root, and no dot-named component, collection layer or reserved family takes it. It does no I/O. Inside an owned folder the store owns every file except those that rules 2 and 3 exclude. Below a folder that is not owned, nothing is owned: rules 1, 2, 4 and 5 hold for the whole subtree.

### The request walk

`find_corpus.corpus_sources` (`src/evermatter/find_corpus.py:614-636`) reads the stored pages in one snapshot query. It then calls `disk_walk(skip=...)` over the caller's whole tree, with `_store_owned_path` (`find_corpus.py:572-579`) as the skip test. `StoreCorpus.other_paths` (`find_corpus.py:476-483`) makes the same walk for every caller of `corpus_paths` (`find_corpus.py:535-569`). The `skip=` test only drops a Markdown entry unstatted. The walk still lists every folder of the tree, owned or not. Its cost grows with the whole tree, while it yields only the unowned files.

The callers are:

- through `corpus_pages` (`find_corpus.py:639`): `activation.py:79`, `audit.py:2826` and `memory_schema.py:2798`;
- through `corpus_sources`: `audit.py:3375` and `epistemic_graph.py:15790`;
- through `corpus_paths`: `find.py:1187`, `context_catalogue.py:998-1003` and `working_set_index.py:1410-1413` (both with `working_set_index._walk_kb`), `audit.py:3647`, `vault.py:11192`, `semantic_contract.py:6150`, `sidecar_repair.py:210`, `record_governance.py:1505`, `extraction_parts.py:769` and `tui/backend.py:498`.

### Three walks, three entry rules

- `find_corpus.walk_md` (`find_corpus.py:775-831`) walks the managed root. Its entry rule is `_classify_walk_entry` (`find_corpus.py:733-761`): the reserved registry, then one `lstat`, then `entry_kind` (`find_corpus.py:694-709`). It refuses a symlink, a junction (from Python 3.12) and a file with another hard link, at every level, because it never descends an entry that is not a real directory. Its name rule (`walk_name_admits`, `find_corpus.py:764-772`) skips the excluded folders and conflict copies. It enters a dot-named folder that no rule excludes.
- `vault.walk_vault_md` (`src/evermatter/vault.py:9256-9286`) walks the whole vault. Its entry rule is `_walk_vault_md_entry` (`vault.py:9206-9230`). It refuses a symlink and, on Windows, every reparse point (`vault._is_reparse`, `vault.py:1763-1765`).
- `working_set_index._walk_kb` (`src/evermatter/working_set_index.py:1080-1113`) walks the managed root for the activation index and the context catalogue. It skips dot-named entries and the convention's skip folders. It applies no entry kind: `entry.is_dir()` follows a symlinked folder, and it yields symlinks, hard-linked files, conflict copies and reserved files.

Each walk yields the listed spelling of each entry. On a filesystem that folds case, a store path whose case differs from the disk's is reached under the disk's spelling. `find_corpus.walk_entry_admits` (`find_corpus.py:846-888`) applies a walk's own entry rule to one path's ancestry through memoised listings. `walk_md_admits` and `vault.walk_vault_md_admits` (`vault.py:9233-9239`) use it, as does audit's single-page lookup (`audit.py:2984`).

### Unowned Markdown below an owned folder

Only rule 2 leaves Markdown that a walk yields inside an owned folder. Conflict copies (rule 3) fail every walk's name rule. Reserved families (rule 5) fail every walk's reserved test.

The one producer of dot-named folders below owned folders is the extraction part writer. `extraction_parts.folder_for` (`src/evermatter/extraction_parts.py:62-71`) puts parts 2 and on of a Source page `X.md` in `.X.parts/part-NN.md`. The folder is dot-named unless the raw-protection floor marks the page's name. The store records:

- the Source page as a stored page. Its front matter carries `extraction_parts`, the number of parts including itself, and `next_part` (`extraction_parts.SOURCE_FIELDS`, `extraction_parts.py:57`; `count_of`, `extraction_parts.py:216-219`). `read.PageMeta.frontmatter_json` (`vault_store/read.py:57-66`) holds it.
- no row for a part in a dot folder. The store owns nothing in a dot folder (`projector._move_parts`, `vault_store/projector.py:1900-1925`). The part is a disk file.
- the parts of a raw-marked Source as stored pages. Their folder is not dot-named, so it is owned and the store serves them.

Scene frames sit in `<video>.frames/` (`scene_frames.py:3-6`). That folder is not dot-named, so the store owns their sidecars. The store records each binary's path, hash and size in `store_binaries`.

A part can outlive its Source's count. `extraction_parts.sweep` (`extraction_parts.py:841-895`) finds surplus and orphan parts through `_knowledge_base_pages` (`extraction_parts.py:760-781`), which reads `corpus_paths`. It removes or reports them.

### The periodic sweep

`file_watcher._sweep_store` runs `Importer.sweep` (`src/evermatter/vault_store/importer.py:346-398`) once per reconcile interval. One sweep makes three traversals:

1. `ownership.iter_owned` (`importer.py:365`, `ownership.py:226-302`) walks the owned folders, and the sweep hashes every page.
2. `_sweep_unowned` (`importer.py:1357-1397`) calls `lexstore.corpus_paths` (`lexstore.py:7582`). `_walk_entries` (`lexstore.py:9616-9652`) walks the managed root, then the whole vault, with no prune and no `skip=` test. It stats the projected file of each stored page.
3. `_layer_pages` (`importer.py:1426-1434`) walks each collection layer with `rglob`.

### The read recorder

`record_store_reads` (`tests/test_vault_store_graph_readers.py:223`) watches `os.stat`, `os.lstat`, `os.scandir`, the open calls and the held filesystem's calls. It records an event only for an owned page path, so it does not see a walk today.

## Goals / Non-Goals

**Goals**

- A store-mode request lists no folder that the store owns, except the anchor, the managed root and the ancestry of a known start folder. Its listings grow with the unowned part of the vault, not with the whole tree.
- A request sees what today's walk sees, with today's freshness, for every class except one named class.
- One walker serves every corpus caller, and each caller keeps its walk's entry rule.
- The sweep traverses the vault once per run.
- A native walker for the sweep is a later decision with a stated gate.

**Non-Goals**

- File mode. Its walks of `walk_md` and `walk_vault_md`, freshness keys and caches stay as they are. `_walk_kb` changes in both modes (D3).
- No new store table, no listing kept between requests, no staleness rule.
- Governance files. `_Governance` and `_access.yaml` stay disk-canonical, and their census walk (`governance/artifact_census.py:449`) does not change.
- Admission. A listed file passes admission before anything parses it, as today (`find_corpus.py:615-619`).

## Decisions

### D1. The store-mode request walk prunes at owned folders

In store mode a corpus read walks the disk with one extra test: it does not list a folder for which `owns_folder` is true. Inside an owned folder every Markdown entry that the walk would yield is a stored page's projection or a rule-2 or rule-3 path (Context). The skip test already drops the projections, so the pruned folder held nothing that the read lists, apart from D2's class.

The walk begins at three kinds of start folder:

- the walk's own anchor and the managed root. Each is listed even when it is owned. The anchor's entries name the unmanaged entries of a `root` vault and the managed root of a `nested` one. Listing the managed root gives every walk its dot-named entries, so the walks of the managed root and of the vault agree;
- each collection layer folder (`collection_store.ownership.layer_folders()`, `collection_store/ownership.py:41-43`). A layer is not owned, but its parent is, so the pruned walk cannot reach it from above;
- each part folder of D2.

Below a start folder, the walk lists every folder that the caller's walk enters, because nothing below an unowned folder is owned. It applies the caller's entry rule, unchanged, to every entry it lists.

A start folder below the anchor is reached through its ancestry, by the rule of `walk_entry_admits`. Each ancestor must be listed by its parent and pass the caller's entry rule as a directory. A symlinked or junction ancestor, or on Windows any reparse point, therefore refuses the start folder as the walk would refuse it. The walk follows the listed spelling of each ancestor. When no listed name equals the component, it follows the listed entry whose case key (`vault_store.path_keys.key`) equals it, so a case-variant folder yields the disk's spelling, as today's walk does. One pass shares one listing memo, so each ancestor is listed at most once per read.

What disappears: the walk keeps today's freshness, because it reads the disk on each request. It needs no table, no staleness rule, no fallback and no watcher.

Alternatives considered:

- **A store table of unowned files, kept by the importer.** Rejected. It adds a staleness class, a freshness bound tied to the reconcile interval, a fallback for a stopped or restarted service, and a per-file `lstat` that cannot apply the walk's ancestor rule. The pruned walk keeps today's freshness with none of them.
- **A names-only walk with exact parity.** Rejected. It lists every folder of the tree, and on a real store-mode vault it was only modestly cheaper than today's walk. The pruned walk listed roughly a tenth of the folders and ran close to an order of magnitude faster.
- **A native walker for requests.** Rejected. Listing every folder is the cost; the pruned walk removes the listings instead of speeding them up.

### D2. Part folders come from the store; one class leaves the request corpus

On a real store-mode vault, the only files that the pruned walk missed were part pages in dot-named part folders below owned folders.

**Part folders named by the store.** The read selects, in its snapshot, the stored pages whose front matter holds `extraction_parts`. The query builds its JSON path from `extraction_parts.SOURCE_FIELDS`, and `count_of` decides on the selected rows, so the field name and the rule each stay in one place. For each page whose count is above one, `folder_for` names the folder. A folder that `owns_folder` owns is left out, because the store serves its parts. Each other folder is a D1 start folder: the walk proves its ancestry, lists it, and yields every entry that the caller's walk would yield. Surplus parts in that folder are listed too, as today, so `extraction_parts.sweep` still finds them.

**The class that leaves.** A request in store mode no longer lists Markdown below a dot-named entry inside an owned folder below the managed root, when no stored page names that entry as its part folder. The class holds:

- a dot-named Markdown file in such a folder;
- a dot-named folder in such a folder that a person or another tool made;
- an orphan part folder, whose Source page is gone or now declares one part.

The store records nothing about these entries, so only a listing of every owned folder finds them. That listing is the cost that D1 removes. The class agrees with the store's own rule: the store owns nothing in a dot folder and serves none of it. Its Markdown is not a page of the store-mode vault. File mode keeps listing it.

**Who still finds the class.** `extraction_parts.sweep` exists to find orphan parts. It is a maintenance pass, not a request, so it asks the shared walker for a full descent (D3). The importer's sweep lists every owned folder anyway (D4). It counts the class's Markdown files and reports the count in the sweep report and in store status, so the gap stays visible.

### D3. One walker serves every corpus caller

`find_corpus` gains one walker. It takes an anchor and an entry rule that answers "dir", "md" or nothing for one entry, the protocol that `walk_entry_admits` already reads. It also takes an optional prune test and start folders. `walk_md`, `walk_vault_md` and `_walk_kb` become that walker with their own entry rules. `corpus_paths` and `corpus_sources` pass the prune test and the start folders in store mode. A caller that needs a full descent in store mode, `extraction_parts.sweep` alone today, asks for it by name. Every caller listed in Context keeps its code apart from its walk's signature.

**`_walk_kb` takes the shared entry rule.** Its name rule stays: dot-named entries, the convention's skip folders compared case-sensitively, and the entries outside the managed root at the top. Its entry rule becomes `_classify_walk_entry`'s: the reserved registry, then `entry_kind`, then the conflict-copy test. `_kb_walk_member` (`working_set_index.py:1061-1077`) gains the conflict-copy and reserved tests, so a stored page is listed as its file would be. This fixes old debt in both modes. The activation index and the context catalogue stop following a symlinked folder, which can lead outside the vault. They stop listing symlinked files, hard-linked files, conflict copies and reserved files, which find and audit already leave out. Keeping the old walk would leave the one corpus walk that crosses the vault boundary, and the shared walker would need a second, unsafe entry rule.

### D4. The sweep traverses the vault once

One traversal of the vault replaces the sweep's three traversals. It lists each folder at most once and yields three sets:

- the owned files, equal to what `iter_owned` yields, with its `on_skip` reports for a partial walk;
- the unowned Markdown files whose rows the sweep checks, equal to today's `lexstore.corpus_paths` plus `_layer_pages`, without the held paths;
- the count of D2's class.

The sweep must hash every owned page, so it still lists every owned folder. For unowned discovery the traversal uses D3's walker rules, and it never stats the projected file of a stored page outside the owned pass. The sweep report gains the traversal's wall time and process CPU beside hashing and import, so later work can see which part holds the sweep's time.

This traversal is the walk that `move-store-hot-paths-to-rust` task 3.4 moves into its low-priority child. If 3.4 lands first, the traversal runs there, and the serving process imports what it reports.

**A native walker for the sweep is a later decision.** This change builds none. A later change may propose one only when all of these hold:

- A CI-measured sweep fixture sized beyond the 5,000-page ceiling of `scripts/latency_curve.py` shows that the traversal, not hashing or import, holds most of the sweep's time.
- The measurement keeps `move-store-hot-paths-to-rust`'s A1, B1, B2, A2 pair order and five repeats.
- That change's stop rule binds the walker. A native sweep walker is an in-process native stage in whichever process runs the sweep. When spike 1 stops group 2, or its native ratio stops other in-process stages, no native walker is built.
- `move-store-writer-out-of-process` has given its final verdict. It decides which process imports the sweep's findings, and so where a walker reports.

### D5. Proof

The workflow that this change alters is a store-mode corpus read. The highest-level check is a find on a store-mode vault whose listings and stats the recorder counts, with results equal to today's.

- **Operation counts gate CI.** `record_store_reads` gains `listings` and `stats` events for every folder and entry inside the vault, whatever the path's owner. Request tests count them at two vault sizes with the same unowned files. Times never gate CI, as `find-recall-efficiency` requires ("Structural Scaling Is The CI Gate").
- **Parity.** For each caller in Context, a test compares the store-mode listing with today's walk minus the store-owned paths and D2's class. The fixture covers both managed-root layouts, collection layers, a declared part folder with a surplus part, an orphan part folder, a raw-marked Source, reserved families, a symlinked folder, a symlinked file, a case-variant folder spelling, a conflict copy and a hard link. The junction and reparse-point cases run in the `windows-held-filesystem` CI job.
- **Timings.** `latency-measurements.yml` gains a non-gating store-mode trend for find and the sweep on the synthetic vault. Measured numbers stay in the owner's private evidence.

## Risks / Trade-offs

- **D2's class leaves store-mode requests.** A person who keeps notes in a dot-named folder inside the managed root no longer finds them through store-mode find, activation or audit. The sweep report counts the class, so the gap stays visible. The class is open to contest (Open Questions).
- **Ancestry listings.** Each start folder below the anchor lists its ancestors once per read. Part folders are few, and their ancestors are shared, so the listings stay far below a whole-tree walk. A vault with many multi-part Sources in distinct deep folders pays more; the count test at two sizes keeps the shape visible.
- **Parity drift.** A later change to one walk's entry rule changes the pruned walk too, because both use the same rule. A change to `owns_folder` that owns a folder holding walkable Markdown would hide it. The parity test fails on either.
- **`_walk_kb` drops entries in file mode too.** The activation index and context catalogue lose symlinked, hard-linked, conflict-copy and reserved entries. Find never listed them, so the two listings now agree.
- **Scale.** A request lists the anchor, the managed root, the unowned subtrees and the ancestry of each start folder, and runs one more snapshot query for part folders. The sweep remains one pass over the tree per interval, off the request path. Its hashing of every page per run is old debt that this change only attributes.

## Migration Plan

1. Ship the shared walker, `_walk_kb`'s entry rule and the parity tests, with the store-mode read still walking the whole tree.
2. Ship the pruned store-mode read with D2's part folders and the count tests. A setting returns store-mode reads to the full walk, as a rollback that needs no deploy.
3. Ship the single sweep traversal, its report fields and the class count.
4. Add the store-mode trend to `latency-measurements.yml`.

No stored data changes, so rollback to file mode needs nothing.

## Open Questions

- Should D2's class leave store-mode requests, as this design decides? The alternative is a names-only listing of every owned folder, which measured only modestly cheaper than today's walk.
- The request skip uses the path's spelling (`ownership.classify` is `PAGE`), while the importer's unowned pass uses held rows (`importer.py:1436-1444`). A file at a page path with no store row is unlisted for requests today, but the importer judges its rows. This change keeps the request's rule.
