## Why

In store mode the vault store is canonical for pages, yet every corpus read still lists every folder of the vault. `find_corpus.corpus_sources` reads the stored pages in one query and then walks the whole tree with a `skip=` test, only to find the Markdown files that the store does not own. `StoreCorpus.other_paths` makes the same walk for every caller of `find_corpus.corpus_paths`. Find, activation, audit, the graph audit, the memory schema check and the working-set catalogue all pay it, and so do the two census walks that prove a cached corpus current. The `skip=` test drops a stored page's file unstatted, but the walk still lists every folder that the store owns. On a large personal vault the walk takes a large share of the recall budget.

Ownership is a rule on the path. `ownership.owns_folder` says, with no I/O, whether the store owns a folder's files. A folder's listing changes only when an entry is created, removed or renamed in it, and each of those changes moves the folder's modification time on the filesystems that the service supports. Git's untracked cache rests on the same fact: it keeps each folder's listing and lists a folder again only when its stat changes. A read can do the same for the owned folders. It stats each one, which is cheap, and lists only those whose stat moved. Each caller's entry rule still judges every entry, so the output stays today's output.

## What Changes

- **A store-mode corpus read lists an owned folder only when its cached listing is stale.** The serving process keeps each owned folder's listing, keyed by the folder's device, inode and modification time. A read stats every owned folder that it reaches, uses the cached listing when the key is unchanged, and lists the folder again when it moved. Unowned subtrees, the collection layers included, are listed on every read, as today.
- **The cache holds every entry that a caller can judge.** It keeps each entry's name and kind as `os.scandir` reports them, for every entry that is not a page by the path rule: dot-named entries, part folders, conflict copies, hard links, excluded names and non-Markdown files. Each caller's own entry rule judges them on every read, with a fresh `lstat` wherever today's rule needs one. The output equals today's walk for every caller.
- **Freshness stays as today, with no watcher dependence.** A created, removed or renamed entry moves its folder's key, so the next read sees it. A folder whose modification time lies within the racy window of the moment that it was listed is listed again at the next read, as git treats a racy index entry.
- **The cache turns itself off where directory times do not move.** A startup probe creates and removes an entry in machine-local state on the vault's volume, where such state exists, and checks that the key moved. The periodic sweep, or without a sweep a periodic full read, compares cached listings with real ones. On any mismatch the cache turns off for that vault, store status says so with an as-of time, and reads walk as today.
- **The memory is bounded.** Each vault's cache has an entry cap and evicts the least recently used folder; a process that serves many vaults, as on Cloud, also caps the total and evicts whole vaults. An evicted folder is listed again.
- **One walker serves every corpus caller.** `walk_md`, `walk_vault_md` and the working-set walk share one walker that takes the cache; each keeps its own name rule. The working-set walk takes the shared reserved and kind tests: it stops following symlinked folders, and stops listing symlinked files, hard links, conflict copies and reserved files, in both modes. Every walk detects a junction on every supported Python version, from the reparse attributes that `walk_vault_md` already reads.
- **The census walks take the same walker and cache**, so the census keeps mirroring the corpus.
- **A setting turns the cache off**, as a rollback that needs no deploy.
- **A native sweep walker** stays a later decision, under a stated margin over the Python traversal on a CI fixture.
- **File mode keeps its walks**, apart from the working-set walk's entry rule.

The change makes no importer, presence-row or watcher-liveness change, and adds no table. Its only stored addition is one `store_meta` record in which the serving process states the cache's state for the vault.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `find-recall-efficiency`: a store-mode corpus read lists an owned folder only when its cached listing is stale, with output equal to today's walk for every caller; the census mirrors it; the cache's memory is bounded; every corpus walk applies the shared reserved and kind tests.
- `live-index-freshness`: the cache turns off for a vault where directory times do not move, checked by a startup probe and by the periodic sweep, and store status reports the cache's state with as-of times.

## Impact

- **Code.** `find_corpus.py` (the shared walker and the listing cache, `walk_md`, `corpus_sources`, `corpus_paths`, `StoreCorpus`), `vault.py` (`walk_vault_md`), `working_set_index.py` (`_walk_kb`, `_kb_walk_member`), `semantic_contract.py` (`_disk_page_census`, `_build_identity_census`), `vault_store/ownership.py` (`iter_owned` hands each folder's listing to the cache's check), `file_watcher.py` (the sweep passes that check) and the store status report. The other callers change only their walk's signature.
- **Store.** One `store_meta` record that no revision tracks. No table and no schema revision.
- **Tests.** The store-read recorder gains listing, listed-entry and stat events. Count tests gate folders listed, folders only stated and entries listed. Parity tests compare each caller's cached read with today's walk across the cases in design D7, including a simulated filesystem whose directory times do not move. Junction, reparse-point and case-variant cases run in the Windows CI job.
- **Measurement.** `latency-measurements.yml` gains a non-gating store-mode trend for find. CI gates operation counts, not times.
- **Related changes.** `make-vault-store-canonical` owns store mode and the ownership rule, and its premise that dot-named pages are corpus inputs stands. `move-store-hot-paths-to-rust` task 3.4 may move the sweep's owned walk into a child; the cache's check then runs as its own pass (design D3). That change's stop rule does not decide a native sweep walker.
- **Docs.** `docs/capabilities.md` is generated from the command registry, and no command changes. The implementing pull request adds a user note.
