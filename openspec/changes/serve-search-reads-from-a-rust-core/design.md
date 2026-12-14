## Context

The serving process runs request threads, the collection store thread and background passes in one CPython interpreter. Under load, a request stage spends most of its wall time waiting for the GIL and for a core, not on its own CPU. Spike 1 (`move-store-hot-paths-to-rust` D2, Result) found the lexical stage's time in admission and in the FTS5 candidate match. Those are outside what an in-process native call replaces. `move-store-hot-paths-to-rust` D1 allows Rust that touches the store only as a separate process.

The serving process holds three resident search indexes for each vault.

- **Vector.** `EmbeddingIndex` (`embeddings._INDEX_CACHE`) holds the chunk matrix `_EmbCache` and the semantic-unit matrix `_UnitCache`. The `.embeddings` sidecar keys them by its token `(epoch, generation, instance)`, the recall-policy identity and the space identity. In-process writes patch the chunk matrix copy-on-write (`_patch_cache`), and a bounded catch-up follows writes made elsewhere (`_catch_up_cache`, `CATCHUP_MAX_*`). Under the `service-v1` resource policy, chunks are scored from disk.
- **Lexical.** `LexicalStore` reads an FTS5 catalogue whose `fts.stemmed` column holds the space-joined output of `bm25.tokenize`. The admitted branch builds `CorpusPostings` and Okapi statistics per admitted set on the request thread (`_admitted_corpus_statistics`). A change journal, ordered by `seq`, names the paths that changed between two positions (`_journal_position`, `_changed_paths`). In store mode the catalogue is the canonical vault store.
- **CLIP.** `ClipIndex._ClipCache`, loaded lazily on the calling thread.

These callers read the three indexes:
- find's vector, admitted-lexical and CLIP lanes;
- activation's carry, units, material, resident-vector and related-page lanes, and the owner's task candidates (`working_set`, `working_set_runtime`);
- `domain_profile_selection`, `topic_brief`, `passage_evidence` and `corpus_aware`;
- the derived-drain thread, through `deferred_write_advisory`;
- warm-up;
- the CLIP-orphan and audit sweeps.

Claims, `semantic_drain`, `capture_inventory`, `ownership_rotation`, the media worker, backfill and face scan read SQL or only write. Their writes reach the resident caches through the patch paths.

No commit hook exists. `find.on_store_commit` fires from derivation and moves none of the three indexes. The indexes advance when their own rows are written.

## Goals / Non-Goals

**Goals**
- One resident copy of each search index per vault, held in a separate process that serves reads on many threads outside the GIL.
- Exactly today's results for every caller: the same candidates, the same scores and order, and the same withheld pages left out. A stage that degrades does so visibly, as a budget skip does.
- Governance stays in Python: admission, receipts, the registries and every decision about a returned candidate.
- A per-vault switch with a cold fallback and no data conversion.
- A contention drill that shows whether the core delivers the gain before any real vault switches.

**Non-Goals**
- Sub-second activation on its own. Admission's per-request work and the remaining Python CPU are separate levers. The drill reports how much remains.
- Moving the store, derivation, admission or query embedding out of Python.
- The catalogue ranking (`bm25()` over FTS5), title contact, trigram search, name mentions and unit-level lexical ranking. They stay on SQLite in Python (D4).
- Switching Cloud cells on. The core follows the same residency policy, and Cloud enablement is a later decision.

## Decisions

### D1. One supervised child, framed messages over inherited pipes

The serving process starts one read-core child, lazily, when the first vault resolves to `rust` (D10). The child holds an index for each such vault. It runs at normal priority, because it serves the request path. It starts with an allowlisted environment, as `sensor_worker` does, and takes its CPU thread count from `runtime_resources.resolve_policy()`.

**Transport.** Messages travel over the child's inherited standard input and output, on every platform. Each frame is:
- a big-endian `u32` header length;
- a JSON header `{id, op, vault, …, blocks[]}` of at most 64 KiB;
- the binary blocks that the header lists, as little-endian arrays (`u32` ids, `f32` vectors and scores, `f64` frame times).

A frame stays at or under 4 MiB, and a larger payload splits into batches. Inherited pipes need no rendezvous name and no ACL, and only the parent holds the other end. End of file tells the child that its parent has gone.

**Schema.** One schema file, `native/read-core/protocol.json`, defines every operation, header field and block. The Rust and Python bindings each load or generate from it, and a test fails when either binding drifts.

**Python side.** One writer lock serialises frames, so a request waits behind at most one feed frame. One blocking reader thread matches replies to futures by `id`, because Windows cannot select on anonymous pipes. Each future waits at most until its stage deadline.

Alternatives considered:
- **A Unix socket and a Windows named pipe** (writer spike item 11). Rejected: a rendezvous name needs an ACL and cleanup, and the parent already holds the child's pipes. A `socketpair` can replace the pipes on POSIX with the same framing.
- **gRPC or Cap'n Proto.** Rejected: a code generator and a second runtime for one local client.
- **A PyO3 module.** Rejected by `move-store-hot-paths-to-rust` D1 and D2: it shares the GIL's process.

### D2. Python feeds the core, and the core opens no SQLite

Today's cache-maintenance code keeps its reads and sends the rows to the core instead of filling Python's matrices and postings. That covers the full build, the bounded catch-up and the in-process patches. The core never opens a database file. The reasons:

- In store mode the lexical catalogue is the canonical vault store. Its `TRUNCATE` checkpoint runs with `busy_timeout=0`, and an open reader keeps commits in the WAL (`collection_store/connection.py`).
- Sidecar rebuilds replace the live file with `os.replace`, and recall migration cuts over by moving a pointer. A reader that holds the old handle keeps reading the unlinked file on Linux. On Windows the replace fails.
- Opens from another process would bypass `reserved_paths` and the store guard's trusted views.
- A second SQLite library would have to read every FTS5 and file-format feature that the serving process's SQLite writes.

The feed costs GIL time in the serving process, as today's cache fills do. The drill measures it.

**Feed paths.**
- **Chunks.** `_load_all_rows`, through `_prepare_corpus_matrix` and `_full_load_locked`, sends `load_begin`, `rows` and `commit`. `_catch_up_cache`, `_advance_matrix` and `_patch_cache` send `patch(from_token, to_token, paths, rows)`. `_purge_cache_paths` sends a patch with no rows. `unload_cache` and the idle reaper send `drop`.
- **Units.** `_load_unit_rows` and `_catch_up_unit_rows` move into the feeder. Unit coverage and the unproved set stay in Python.
- **CLIP.** `_load_all_rows`, `_patch_cache`, `_purge_cache_paths` and `unload_cache`.
- **Lexical.** The catalogue rows that `_read_catalogue_rows` reads (D3).

**Frames and batches.** A vector frame header names:
- the index kind, the vault and the sidecar role (`serving`, or `building` during recall migration);
- the token `(epoch, generation, instance)`;
- the space identity, the recall-policy identity and `dim`.

Rows carry a `u32` path id and a `u32` chunk index. Unit rows add the parent id and their opaque stamps, which the core returns unchanged. CLIP rows add the frame time as `f64`, NaN for a still image. The vectors cross as one `f32` block.

The core applies a patch only when its `from_token` equals the token it holds, as `_patch_cache` requires today. Feed batches hold 512 rows (`MATRIX_LOAD_YIELD_ROWS`), with at most four batches in flight unacknowledged. The core builds each load to the side and swaps it in atomically.

**Ids.** Python interns paths to `u32` ids per vault. It sends each path string once, with its first row. Ids never cross as meaning; Python maps every returned id back to its path.

### D3. Lexical reads are served at exactly the caller's snapshot

Python decides admission and reads the catalogue in one pinned snapshot. The governance kernel forbids statistics that use a page state the caller's admission never decided ("A read never uses a page's withheld state to choose its result"). The core therefore serves a lexical read at exactly the caller's snapshot, never a newer one.

**Snapshot name.** A request names its snapshot as `(epoch, seq, stamp)`.
- `seq` and `stamp` are the journal position (`_journal_position`). The request already reads them in `_catalogue_rows`.
- `epoch` hashes every input that re-keys all pages:
  - `catalog_identity` and the managed root (the identity context);
  - `semantic_index.PARSER_VERSION`;
  - the lexical `SCHEMA_VERSION` and the journal's `schema_version`;
  - the vault's store or sidecar mode.

The frequency revision and the recall checkpoints are not part of the name. The revision changes on every row write, and the journal already orders those writes. The checkpoints feed admission only.

**The journal.** Its `seq` is an `INTEGER PRIMARY KEY` that triggers write inside the writer's transaction, so `seq` order is commit order within one catalogue. The random `stamp` detects a replaced or restarted catalogue. The journal covers `pages`, `fts_content` and `unit_revisions`, which together hold every input of the statistics. It keeps a bounded number of rows. A gap wider than that reads as no answer, and the vault rebuilds.

**Feed per changed path:**
- the path id, plus `rowid`, `in_kb`, `in_vault` and `carried`;
- the navigation flag, which Python computes with `_excluded_rows_clause(navigation=True)`;
- the status-label id, for carry statistics;
- the page's identity, or none when the page has no full-text row;
- the stemmed text whenever the identity is present, which the core splits on single spaces;
- or a tombstone.

A frame is `apply(epoch, from, to, pages[])`. The core accepts it only when `from` equals its head.

**Boundaries and serving.** Each applied `to` leaves an immutable, shared state in the core, called a boundary. Python is the only feeder, so its client keeps a copy of the boundary list. For a request pinned at `P`:
1. When `P` is a retained boundary, the core serves at it.
2. Otherwise Python takes the newest retained boundary `B ≤ P` whose gap the request's own snapshot can name (`_changed_paths(conn, B, P)` is not `None`). It reads those paths' rows at `P`, as `_read_catalogue_state` does today, and sends them with the query.
   - When `B` is the head, the core installs the delta as the new head. The contiguity check makes that single-flight.
   - Otherwise the delta is an overlay for this request only.
3. When no such `B` exists, the core replies `unavailable`.

A background feeder builds the first state, rebuilds after an epoch change, and follows commits eagerly in bounded batches.

**Retention.** The core keeps boundaries younger than 60 seconds. That covers the longest request budget, the MCP door's. It keeps at most 64 boundaries and at most 64 MiB of superseded page versions, and evicts the oldest first. An epoch rebuild drops the old epoch when it starts, so only one copy of the index is ever resident.

**Replies.** Every reply names the `(epoch, seq)` it served. Python discards a reply whose snapshot differs from the one it asked for. An `unavailable` reply names its reason: `retired`, `rebuilding`, `no_journal` or `epoch_mismatch`. Python then refuses the whole stage, as a missed deadline does today. `no_journal` covers a store migrated before the journal existed, until its next derivation adopts one.

**Reuse across boundaries.** The core may reuse a statistics entry from boundary `B1` at `B2` when no path that changed in `(B1, B2]` is in the admitted set. That check is exact and costs time in proportion to the changed paths. It replaces today's fingerprint over every admitted row.

### D4. Lexical candidate selection and ranking parity

**Which callers use the core's lexical ranking.** It serves the admitted branch only. `request_admission` sets `catalogue_ranking` when `release_walk_filter(...)` is `None` and the snapshot is complete. That requires an empty policy, no tombstones, unrestricted raw and connector access, and no collection-store route or bound-writer restriction. In that case the owner ranks with FTS5 `bm25()`, and that path stays in Python. Otherwise every caller, owner or restricted, ranks with admitted Okapi, and the core serves that. A vault's configuration therefore decides whether the core speeds up its lexical stage.

**The rule.**
```
pool       = admitted ∩ allowed? ∩ {scope = 1, identity ≠ none} ∩ ¬navigation? ∩ ¬raw?
candidates = { p ∈ pool : tf(p, t) > 0 for some t ∈ tokens }
result     = score_counts(candidates, tokens, k, filters)
```
Ties break on `(-score, path)`, with paths compared by code point. That is the same order as comparing their UTF-8 bytes.

**Why the candidates equal today's.**
- `score_counts` (bm25.py) already drops a page that holds no query token. It applies the term units, the corroboration groups and the minimum matched terms itself.
- Today's MATCH can only narrow further when `MATCH "t"` misses a page that holds `t`.
- A stem is a run of letters, numbers and marks after NFKC normalisation and casefolding, and unicode61 keeps such a run as one unchanged token.
- A CI test proves that last claim for the SQLite and the Unicode tables that CI runs: every NFKC-casefolded word made of letters, numbers and marks tokenises to itself under `_FTS_TOKENIZE`. It is a test, not a runtime branch.

**Okapi parity.** The scorer reproduces `rank_bm25` 0.2.2, as today's Python admitted ranking does. The idf floor averages over the admitted vocabulary in first-seen order. The core keeps that order, and keeps the token list ordered with its duplicates.

**Inputs that cross as data:**
- the snapshot and any overlay, and the scope;
- the admitted digest, plus the ids on a miss, and the `allowed` ids;
- `tokens`, in order with duplicates;
- `k`, already resolved;
- `min_matched_terms` and the term-unit rows;
- `corroboration_tokens`, where none and empty differ, and `corroboration_groups`;
- the navigation and raw-material flags.

**Term budget: two calls on one corpus handle.** The core first returns the frequencies of the measured stems. Python then chooses the query units as it does today, with `select_query_units`, `_term_units` and the excluded stems. A second call ranks. The language-specific unit rules stay in one place, in Python.

**Carry statistics** (`carry_term_statistics`). For each stem the core walks its postings in catalogue rowid order and counts the admitted hits that are `in_kb`, not navigation, not raw and carryable. It stops at `limit + 1` and keeps the first `limit` in sorted order. Python sends the shipped status-label class table. A page with a vault-defined label comes back to Python for classification, with a cursor to continue.

**What stays on SQLite in Python:**
- catalogue `bm25()` ranking, with its SQL corroboration;
- title contact (`title_fts`);
- trigram search;
- name mentions;
- unit-level lexical ranking (`_admitted_unit_statistics` and `bm25(unit_fts)`). Its corpus is a governance product built per caller, with selected interpretations, owner-only parents and ambiguous-reference rules.

### D5. The governance boundary

The core holds no admission logic, no policy and no registry. Python decides the admitted set as it does today and sends the set's identity, which is the content digest of its sorted paths. The core keeps the last 16 sets by digest. On a miss, Python sends the sorted `u32` ids.

The digest keys statistics by the admitted relation's content, as the governance kernel requires. `Admission.identity()` names the caller instead, and it is absent for the owner under an empty policy. So it is not the key.

Every candidate that the core returns goes back through today's admission and receipt path before anything is released. Registry behaviours, roles and learned cues cross as data in the request, never as constants in Rust. Each read operation of the core registers with the governance kernel's canary run, with its argument generator. The canary then proves that no engine read returns a withheld page to a filtering caller.

The digest still requires Python to build and hash the whole admitted set on every request. That per-request cost is old debt owned by the admission-caching work. The drill reports it on both engines.

### D6. Vector, unit and CLIP reads

**Per-request filters.** Python sends the allowed set, the store-withheld set, the page cut's deny set and the stale paths. Each one crosses as a digest, plus its ids on a miss. A cut reduces to a deny set: `keeps(p)` is true exactly when `p` is not in `cut.withheld`. The core:
- masks before it scores;
- clamps `k` to the eligible rows, with today's NaN guard;
- reports `incomplete` when everything is withheld;
- returns `population_out`, the scores of every eligible row, as an `f32` block.

**Operations.**
- `select_chunks` and `search` return `(path id, chunk index, score)`.
- `best_chunks` returns, per page, the best score, its chunk index and the row count.
- `search_many`, which today asks a lazy `admits` callable per file, becomes score-ordered windows. Python applies `admits` and asks for the next window.
- `search_semantic_units` takes a per-parent admission bitmap. It returns the proposals with their ties, the bound on omitted scores and a completeness flag. Python then maps them through `AdmittedParents` as today.
- CLIP search returns its hits and the chance band's inputs over every indexed image. `chance_level` needs only the count, the median and the MAD.

**Freshness: vector and CLIP reads never wait.** The core serves only the token it holds. For each query, Python:
1. Peeks the sidecar token and checks the policy and space identities.
2. Queries the core when the core is current.
3. Queries with the stale ids as a deny mask when the core lags within today's catch-up bounds, and wakes the feeder.
4. Otherwise reports the lane as cold or degraded and starts a background full feed.

**Behaviour change, named.** Chunk reads keep today's rule. Unit and CLIP reads change: today they catch up or load fully on the request thread. Under `rust`, a cold or lagging unit or CLIP index degrades its lane visibly while the feeder fills it. `_all_vector_snapshot` callers that join a load today change the same way: audit, unmanaged `corpus_aware` and non-deferred `select_chunks`. The sweeps that need every path (the CLIP orphans and audit) ask the core for a path list, or read SQL.

### D7. Request reads run ahead of worker reads

The core runs two queues on one bounded thread pool. A request read always runs before a queued worker read. Worker reads come from the derived drain's advisory, warm-up and the sweeps. Each frame header carries its class. The feed runs on its own thread in the core. It never takes a pool thread from a request, and it holds an index's write side only for the atomic swap.

### D8. Supervision, faults and the cold fallback

1. **Handshake.** Within 5 seconds of starting, the child reports the schema hash and the build. A mismatch serves the vault on `python`, with reason `version_mismatch`.
2. **Liveness.** The parent pings every 5 seconds when the child is idle, and kills a child that does not answer within 10 seconds.
3. **Faults.** A fault is an exit, a protocol error, a failed handshake or a hung ping. An `unavailable` reply, a missed deadline and a discarded snapshot mismatch are not faults.
4. **Restart.** After a fault, the parent restarts the child after `backoff.capped_doubling(2.0, 300.0, …)`, as the media worker does. It feeds the child again off the request path. The index stages degrade while it refills.
5. **Fallback.** Three faults within 10 minutes switch the affected vaults to the Python read path. A fault that one vault's frame caused, such as a caught panic or a protocol error in that vault's frame, switches only that vault. The switch holds until the setting is written again or the service restarts. Each restart feeds every index again, and a poison page fails again on each feed, so a third fault in the window means the vault has spent most of it degraded.
6. **The cold fallback.** On a switch, the core drops the vault before Python loads anything. Python then loads lazily, as it does today. Python builds no resident copy while the core serves, so only one copy is ever resident. A fallback's peak is therefore the time Python takes to load the index, as on a cold start today.
7. **Stop.** At a managed stop, the parent closes the child's input, then terminates it and kills it after a grace period.

### D9. Visible degradation and status

**Lexical.** A degraded stage returns a catalogue result with no rows and a readiness status that names the engine.
- A missed deadline uses today's deadline status, so the existing abstain paths fire.
- An `unavailable` reply uses a new status that schedules no repair.
- Callers record the stop as they do today (`note_stopped`, `note_truncated`). That fills the response's `budget` block and the call-ledger entry.

**Vector and CLIP.** These use today's `CorpusMatrixCold`, `degraded_out` and lane statuses, with a reason. The find trace's `backend` field names the engine.

**Status.** `resource_status.collect()` gains `caches.read_core`, which `evermatter status` and the terminal UI show.
- Per vault: the setting, the engine in use, the fallback reason, the faults in the window, the restarts and the child's pid.
- Per index: the held token or `(epoch, seq)`, the boundaries, the superseded bytes, the rows and bytes, and the feed lag.

An unknown or partial state shows as such, never as zero.

### D10. The per-vault setting

The machine config gains `read_engine`, a map from `state_paths.vault_state_key()` to `python` or `rust`. A missing entry means `python`. An invalid value reads as `python`, and status names the reason. The CLI and the service already share this file, so a switch takes effect without a restart. The reader memoises the value by the file's signature, as `store_mode_for_reads` does. An `EVERMATTER_READ_ENGINE` environment value overrides it for tests and drills only.

Switching back to `python` needs no data conversion: the core holds only derived state.

### D11. The memory bar and named copies

The core replaces Python's resident chunk matrix, unit matrix, admitted postings and statistics, and CLIP matrix for each `rust` vault. These stay as named copies outside the core, and the drill's memory figure counts them:
- `sensed_model`'s cosine cache, up to `MAX_COSINE_UNITS` vectors;
- the claims matrix (`_ClaimCache`), which no request reads;
- the projection runtime's projected indexes, used for governed projected serving only;
- `recall_migration`'s shadow index, used during a migration only;
- a restricted caller's request-local corpus statistics in `working_set`, which are not resident.

The core follows today's residency policy, so under `service-v1` chunks stay disk-scored and Python reads them as today.

### D12. Packaging and CI

The core ships as the binary of the companion distribution `evermatter-native`, in the shape that `move-store-hot-paths-to-rust` D5 records:
- maturin builds it with `bindings = "bin"`;
- the main distribution names it as the extra `evermatter[native]`;
- wheels cover manylinux and musllinux on x86_64 and aarch64, win_amd64 and macOS arm64;
- the main wheel stays pure, and its sdist needs no Rust.

The managed install adds the extra only when a published companion wheel matches the platform, and never builds it from source. Each image installs the companion from the release's `build-artifacts` wheels. Every shipped install line writes `<exomem-release>` where the version goes. Without a companion, `rust` falls back to `python` with reason `not_installed`.

**CI.** `ci.yml` builds the core once per run, with a cached cargo build, and passes the binary to the jobs that need it. The differential test module joins `tests/pr_guard_modules.txt`, so every pull request runs it, including one that changes only `lexstore.py`, `bm25.py` or `embedding_index.py`. A `rust-read-core.yml` workflow runs `cargo test` and `cargo clippy` on changes under `native/` and on manual dispatch.

### D13. Proof

**Differential test.** It builds a scratch vault, runs every core operation on both engines and requires equal candidates, scores, order and incomplete flags. It covers:
- restricted callers, authorization sessions, tombstones and Records;
- the caller's own writes and released cuts (`cut_admitted`);
- withheld rows, stale paths, catalogue-routed requests and snapshots pinned behind the head.

It extends `tests/test_admitted_ranking_equivalence.py`.

**The tokeniser test.** The unicode61 probe of D4.

**The contention drill.** It builds the drill that `move-store-hot-paths-to-rust` task 3.6 names, once, with an engine arm, so that task reuses it.
- **Corpora and mix.** It runs on a scratch vault built from the Zipf and unspaced-script corpora. The mix holds an owner activation in store mode with tombstones, so that the admitted branch serves; a restricted activation; a find; and a save acknowledgement. Every inventoried background pass runs beside it.
- **Engines.** It compares `python` and `rust` in five A/B/B/A repeats. Each engine and repeat runs as its own job, to stay under the hosted job limit.
- **Reports.**
  - per-stage p50 and p95;
  - the feed's GIL time;
  - the cost of sending the admitted sets and `population_out`;
  - admission's whole-set cost on both engines;
  - the peak resident memory of the serving process and the core against a Python-only baseline;
  - the Python CPU per request against a sub-second budget.
- **With and without admission caching.** It runs both once that work has merged.

**The bar.**
- For activation and find under background load, the `rust` engine's slowest p95 beats the `python` engine's fastest.
- Under background load, the index stages stay within 1.5 times their time alone.
- Peak memory stays at most 1.1 times the baseline.

**The stop rule.** No real vault switches to `rust` before the drill meets the bar. A miss records the figures and their cause, and the owner decides the next step.

## Risks / Trade-offs

- **A large write forces a rebuild.** One transaction that writes more journal rows than the journal keeps, such as a registry pass or a rebuild, forces a full lexical rebuild. The lexical stage degrades during it. → The feeder rebuilds in bounded batches off the request path, and status shows the rebuild.
- **The tokeniser parity assumption.** A service interpreter whose SQLite or Unicode tables differ from CI's could tokenise differently. → The probe test runs in CI on each supported runner. The differential test catches a mismatch for the corpora it covers.
- **The feed costs GIL time.** The serving process still reads the rows it feeds. → The feed replaces today's cache fills one for one, and the drill measures it.
- **Unit and CLIP lanes change on a cold index** (D6). → The lane is visibly degraded and the feeder fills the index. The differential test covers the warm case only.
- **A second process.** It adds memory, a supervisor and a failure mode. → The child starts only for `rust` vaults. Its memory replaces Python's copies, and the fallback is cold.
- **Pipe throughput for vectors.** A full vector feed crosses the pipe once per start. → The feed runs in bounded batches with acknowledgements, off the request path.

## Migration Plan

1. Merge with every vault on `python`. Nothing changes until a vault selects `rust`.
2. Release the companion wheels, with the images and the managed install.
3. Run the contention drill. Only when it meets the bar, switch the owner's vault to `rust` on the personal service.
4. Undo: set the vault to `python`. The core drops the vault, and Python loads lazily.

## Open Questions

None that block the build. Enabling Cloud cells, and removing the Python index code once every vault runs `rust`, are later decisions.
