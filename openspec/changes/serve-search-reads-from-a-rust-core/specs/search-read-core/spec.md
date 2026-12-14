## ADDED Requirements

### Requirement: A separate process serves the resident search indexes of a rust vault

For each vault whose read engine resolves to `rust`, a supervised read-core child process SHALL hold the vault's resident vector chunk matrix, semantic-unit matrix, admitted lexical postings and statistics, and CLIP matrix. The serving process SHALL NOT hold a resident copy of those indexes for that vault while the core serves it. The child SHALL start only when at least one vault resolves to `rust`.

#### Scenario: A rust vault keeps one resident copy

- **WHEN** a vault on `rust` serves find and activation after its feed completes
- **THEN** the core holds the vault's vector, unit, lexical and CLIP indexes
- **AND** the serving process holds none of them for that vault

#### Scenario: No rust vault, no child

- **WHEN** every vault on the service resolves to `python`
- **THEN** no read-core process runs, and every read takes today's Python path unchanged

### Requirement: The serving process feeds the core, and the core opens no database file

The core SHALL open no database file. The serving process SHALL feed it the rows that today's cache-maintenance code reads, in bounded batches off the request path. The core SHALL apply a change only when it continues the state that the core holds.

#### Scenario: A sidecar is rebuilt

- **WHEN** a vault's embedding sidecar is rebuilt and replaced while the vault is on `rust`
- **THEN** the core keeps no handle on the old file, and the feeder sends the rebuilt rows

### Requirement: The core never changes what a caller sees

The core SHALL hold no admission logic. The serving process SHALL decide the admitted set and send its content digest, and the full set only when the core does not hold that digest. The core SHALL compute statistics and rank over the admitted set only. It SHALL filter vector, unit and CLIP search by the allowed, withheld, cut and stale sets that Python sends.

#### Scenario: Both engines return the same result

- **WHEN** the same request at the same snapshot runs on `python` and on `rust`, for an owner or a restricted caller, with tombstones, Records, released cuts, withheld rows or stale paths present
- **THEN** both return the same candidates, scores, order and incomplete flags

#### Scenario: A withheld page never moves a rust score

- **WHEN** a restricted caller ranks on `rust` while a page it may not see matches the query
- **THEN** the page is neither returned nor counted in any statistic that orders the result

### Requirement: Python decides every candidate that the core returns

Python SHALL decide every candidate that the core returns again, through the same admission and receipt path as the Python engine, before it releases anything. Registry behaviours, roles and learned cues SHALL cross as request data. Every core read operation SHALL be registered with the governance kernel's canary run.

#### Scenario: A new core read joins the canary run

- **WHEN** the core gains a read operation
- **THEN** the canary run enumerates it with its argument generator, and fails if it returns a withheld page to a filtering caller

### Requirement: A lexical read is served at exactly the caller's snapshot

A lexical read on `rust` SHALL be served at the caller's pinned snapshot, named by the catalogue epoch and journal position, and never at a newer one. Each reply SHALL name the snapshot it served. Python SHALL discard a reply that names another snapshot. When the core cannot serve that snapshot, it SHALL reply `unavailable` with a reason, and the stage SHALL degrade visibly.

#### Scenario: A commit lands during a request

- **WHEN** a page changes after a request pinned its snapshot and before the core answers
- **THEN** the core ranks with the page as it stood at the pinned snapshot

#### Scenario: The snapshot is too old

- **WHEN** a request's snapshot lies before every state the core retains, and its gap cannot be named
- **THEN** the core replies `unavailable`, and the lexical stage is reported as stopped, as a missed deadline is

### Requirement: Vector and CLIP reads on rust never wait for a load

A vector, unit or CLIP read on `rust` SHALL be served from the index the core holds now. It SHALL mask the paths whose vectors lag within today's catch-up bounds. When the index is cold or lags beyond those bounds, the lane SHALL report itself cold or degraded with a reason while a background feed fills it.

#### Scenario: A cold CLIP index on rust

- **WHEN** a find runs on `rust` before the vault's CLIP index has been fed
- **THEN** the CLIP lane reports itself degraded with a reason, and the other lanes answer
- **AND** no load runs on the request thread

### Requirement: Request reads run ahead of worker reads

The core SHALL run a queued request read before any queued worker read. The feed SHALL never take a thread that serves reads.

#### Scenario: A background pass and a request read at once

- **WHEN** the derived drain's advisory and an activation both wait in the core's queues
- **THEN** the activation's read runs first

### Requirement: Core failures degrade visibly and fall back cold

A reply that misses its stage deadline SHALL degrade that stage as a budget skip does. An exit, a protocol error, a failed handshake or an unanswered ping SHALL count as a fault, and the supervisor SHALL restart the core with capped backoff. Three faults within 10 minutes SHALL switch the affected vaults to the Python read path until the setting is written again or the service restarts. On a switch, the core SHALL drop the vault before Python loads its indexes.

#### Scenario: The core crashes repeatedly

- **WHEN** the core exits three times within 10 minutes
- **THEN** status reports the vault on `python` with the reason `faults`
- **AND** reads keep their results, served by the Python path

### Requirement: Status names the read engine

Status SHALL show, for each vault, the read-engine setting, the engine in use, any fallback reason, recent faults and restarts. For each index it SHALL show the snapshot or token held, the boundaries and superseded bytes, the rows and bytes held, and the feed lag. A value the service cannot read SHALL show as unknown, never as zero.

#### Scenario: The owner checks status during a fallback

- **WHEN** a vault set to `rust` serves on `python` after repeated faults
- **THEN** `evermatter status` shows the setting `rust`, the engine `python` and the reason

### Requirement: The read engine is a per-vault setting

The machine config SHALL hold the read engine per vault, keyed by the vault's state key, with `python` as the default. An invalid value SHALL read as `python`, with a reason in status. A change SHALL take effect without a service restart. Switching a vault back to `python` SHALL need no data conversion.

#### Scenario: Switching back

- **WHEN** the owner sets a vault from `rust` to `python`
- **THEN** the core drops the vault, and the next reads take the Python path with today's results
