## Why

In store mode the vault store is canonical for pages, yet every corpus read still lists every folder of the vault. `find_corpus.corpus_sources` reads the stored pages in one query and then walks the whole tree with a `skip=` test, only to find the Markdown files that the store does not own. `StoreCorpus.other_paths` makes the same walk for every caller of `find_corpus.corpus_paths`. Find, activation, audit, the graph audit, the memory schema check and the working-set catalogue all pay it, and so do the two census walks that prove a cached corpus current. The `skip=` test drops a stored page's file unstatted, but the walk still lists every folder that the store owns. On a large personal vault the walk takes a large share of the recall budget.

Ownership is a rule on the path. `ownership.owns_folder` says, with no I/O, whether the store owns a folder's files. A folder's listing changes only when an entry is created, removed or renamed in it, and each of those changes moves the folder's modification time on the filesystems that the service supports. Git's untracked cache rests on the same fact: it keeps each folder's listing and lists a folder again only when its stat changes. The repository already relies on it: `governance/artifact_census.py` keeps a per-process listing cache keyed by each folder's stat, for the artifact census and for `vault_listing`. A read can do the same for the owned folders. It stats each one, which is cheap, and lists only those whose stat moved. Each caller's entry rule still judges every entry, so the output stays today's output.

## What Changes

- **A store-mode corpus read lists an owned folder only when its cached listing is stale.** The change extends the existing listing cache of `artifact_census` with a corpus entry kind; it adds no second cache. The key stays the folder's device, inode, modification time and change time. A read stats every owned folder that it reaches, uses the cached listing when the key is unchanged, and lists the folder again when it moved. Unowned subtrees, the collection layers included, are listed on every read, as today.
- **Only the corpus reads take the cache.** `corpus_paths`, `corpus_sources` and the two census walks hand the cache to the walker. Every other caller of `walk_md` and `walk_vault_md` keeps its walk.
- **The corpus entry holds only what a caller can yield or refuse.** It keeps folders, links, reparse points, entries of unknown kind and Markdown files that are not pages by the path rule, with a digest of every listed name. It holds no page and no plain non-Markdown file, which no corpus walk yields. Each caller's own entry rule judges the kept entries on every read, with a fresh `lstat` wherever today's rule needs one. The output equals today's walk for every caller.
- **Freshness stays as today, with no watcher dependence.** A created, removed or renamed entry moves its folder's key, so the next read sees it. A folder whose modification time lies within the racy window of the moment that it was listed is listed again at the next read, as git treats a racy index entry.
- **The cache turns itself off where directory times do not move.** One guard in the cache module holds the probe, the racy rule and the comparing read, and it covers the existing artifact census and `vault_listing` too. A startup probe creates and removes an entry in a dedicated probe folder in machine-local state on the vault's volume, where such state exists, and checks that the key moved. The periodic sweep, or without a sweep a periodic comparing read off the request path, compares cached listings with real ones. On any mismatch the cache turns off for that vault, store status says so with an as-of time, and every cached read lists as today.
- **Staleness has a stated bound.** On a mount where the local probe passes but changes made elsewhere do not move folder times, such as a FUSE or cloud-drive mount, a read can serve a stale listing for at most one reconcile interval. The next comparison finds the mismatch and turns the cache off.
- **The memory is bounded.** The corpus entries of each vault have an entry cap, sized on the kept entries, and the least recently used folder is evicted past it. The cache's existing limit of eight vaults per process bounds the total. An evicted folder is listed again. Store status reports the hits and misses with an as-of time.
- **One walker serves every corpus caller.** `walk_md`, `walk_vault_md` and the working-set walk share one walker that takes an optional cache; each keeps its own name rule. The working-set walk takes the shared reserved and kind tests: it stops following symlinked folders, and stops listing symlinked files, hard links, conflict copies and reserved files, in both modes. `entry_kind` detects a junction from the `st_reparse_tag` of the `lstat` that it already gets, on every supported Python version, with no extra call.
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

- **Code.** `governance/artifact_census.py` (its listing cache moves to its own module, `listing_cache.py`, with the corpus entry kind and the guard; the census and `vault_listing` keep their API and output), `find_corpus.py` (the shared walker, `walk_md`, `corpus_sources`, `corpus_paths`, `StoreCorpus`, `entry_kind`), `vault.py` (`walk_vault_md`), `working_set_index.py` (`_walk_kb`, `_kb_walk_member`), `semantic_contract.py` (`_disk_page_census`, `_build_identity_census`), `vault_store/ownership.py` (`iter_owned` hands each folder's listing to the cache's check), `file_watcher.py` (the sweep passes that check) and the store status report. The other callers of `walk_md` and `walk_vault_md` keep their walk and output.
- **Artifact census and `vault_listing`.** They stop serving cached listings for a vault whose cache is `off`, and list every folder there. In every other state they serve as today.
- **Junctions on Windows with Python 3.11.** `entry_kind` now sees a junction there, so `ownership.iter_owned` skips it and reports it, and `relayout/inventory.py` counts it as a skipped junction. Pages below a junction stop being imported there. The sweep keeps their stored pages, because `importer._below_any` treats a path below a skipped entry as unread, not missing.
- **Store.** One `store_meta` record that no revision tracks. No table and no schema revision.
- **Tests.** The store-read recorder gains listing, listed-entry and stat events. Count tests gate folders listed, folders only stated and entries listed. Parity tests compare each caller's cached read with today's walk across the cases in design D7, including a simulated filesystem whose directory times do not move. Junction, reparse-point and case-variant cases run in the Windows CI job, with the junction case for `iter_owned` and the relayout inventory. A store-mode test on one direct walker caller proves that it still sees page files.
- **Measurement.** `latency-measurements.yml` gains a non-gating store-mode trend for find. CI gates operation counts, not times.
- **Related changes.** `make-vault-store-canonical` owns store mode and the ownership rule, and its premise that dot-named pages are corpus inputs stands. `move-store-hot-paths-to-rust` task 3.4 may move the sweep's owned walk into a child; the cache's check then runs as its own pass (design D3). That change's stop rule does not decide a native sweep walker.
- **Docs.** `docs/capabilities.md` is generated from the command registry, and no command changes. The implementing pull request adds a user note.
