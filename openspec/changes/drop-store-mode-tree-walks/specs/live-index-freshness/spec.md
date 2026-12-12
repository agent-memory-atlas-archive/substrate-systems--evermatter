## ADDED Requirements

### Requirement: The listing cache serves listings only when the premise is proven

The listing cache SHALL serve a corpus listing only in the `on` state. It SHALL start `unproven`, and turn `on` after a startup probe passes or a whole comparison finds the premise holding, unless a mismatch record exists. It SHALL probe only in a dedicated subfolder of the vault's machine-local state folder, never in the vault, when that folder is writable and on the vault's volume, after the subfolder's time is older than the racy window. A failed probe SHALL turn the cache `off`.

#### Scenario: A filesystem whose folder times do not move

- **WHEN** the startup probe creates and removes an entry and the folder's key does not move
- **THEN** the cache turns `off` with the probe's reason
- **AND** every corpus read lists every folder as today

### Requirement: A vault leaves the unproven state only on evidence

A vault's cache SHALL leave `unproven` only when a probe passes or a whole comparison finds the premise holding, which turns it `on` unless a mismatch record exists; when a probe fails or a comparison finds a mismatch, which turns it `off`; or when the rollback setting turns it `disabled`. A whole comparison SHALL find the premise holding only when it compared every owned folder, found no mismatch, and saw at least one folder whose names changed with a moved key.

#### Scenario: No watcher and no probe target

- **WHEN** a vault has no watcher, its machine-local state folder lies on another volume, and corpus reads arrive
- **THEN** the cache stays `unproven` and reads list every folder as today while no owned folder changes
- **AND** the cache turns `on` after the first whole comparison that sees an owned folder change with its key moved

### Requirement: A read writes no cache state on the request thread

A corpus read SHALL NOT change the cache's state or write its status record on the request thread. A mismatch that a read's own listing finds SHALL go to a background thread, which changes the state and writes the record.

#### Scenario: A read in unproven finds a mismatch

- **WHEN** a corpus read in `unproven` lists an owned folder whose names changed while its key did not move
- **THEN** the read returns today's walk without waiting on a state write
- **AND** a background thread turns the cache `off` and writes the record

### Requirement: Only the serving process probes

Only the serving process SHALL run the startup probe, on a background thread, off the request path. A CLI process SHALL NOT probe.

#### Scenario: Requests do not wait for the probe

- **WHEN** the service starts on a store-mode vault and a request arrives while the probe runs
- **THEN** the request reads with the cache `unproven` and lists every folder as today

### Requirement: The existing users of the listing cache obey its off state

The full listings that the artifact census and `vault_listing` read SHALL obey the same guard as the corpus listings. They SHALL serve cached listings in `unproven` and `on`, as today, and SHALL list every folder in `off`.

#### Scenario: The egress census on a frozen filesystem

- **WHEN** the cache is `off` for a vault
- **THEN** the artifact census and `vault_listing` list every folder and keep their output

### Requirement: A comparison turns the listing cache off on a mismatch

A comparison SHALL find a mismatch when the digest of an owned folder's names differs from its corpus entry's digest while its stats before and after the listing equal the cached key, the cached listing is not racy, and its modification and change times are older than the racy window. On any mismatch the cache SHALL turn `off` for that vault and record the mismatch, and every read SHALL list every folder as today.

#### Scenario: The sweep finds a frozen folder

- **WHEN** an owned folder gains an entry without its modification time moving, and the periodic sweep lists it
- **THEN** the comparison finds a mismatch and the cache turns `off` for that vault
- **AND** the next corpus read lists the new entry

#### Scenario: No probe target

- **WHEN** the vault's machine-local state folder lies on another volume
- **THEN** the cache stays `unproven` and reads list every folder as today until a whole comparison finds the premise holding

#### Scenario: A process without a sweep still compares

- **WHEN** no sweep has compared within one reconcile interval in the serving process, the cache is `unproven` or `on`, and corpus reads used it since the last comparison
- **THEN** a child process lists every owned folder and returns each folder's stats and name digest, and the cross-process parts of the ownership key
- **AND** the serving process compares them with its entries off the request thread, and runs no reconcile walk itself
- **AND** requests keep their cached reads meanwhile

### Requirement: A comparison reads corpus name digests only

A comparison SHALL compare corpus entries only, by the digest of each owned folder's names, and SHALL NOT compare a full listing.

#### Scenario: A dangling symlinked file is no mismatch

- **WHEN** the target of a symlinked file in an owned folder disappears and the folder's key does not move
- **THEN** no comparison finds a mismatch, because no comparison reads a full listing

### Requirement: A mismatch record keeps the cache off

A later process SHALL honour a mismatch record: neither a passing probe nor a whole comparison SHALL turn the cache on while the record exists. Only the rollback setting's reset, or a probe that passes while the vault root's device differs from the one that the record holds, SHALL clear the record. A change of the vault root's device alone SHALL NOT clear it.

#### Scenario: A whole comparison does not clear a mismatch record

- **WHEN** a mismatch record exists for a vault and a later whole comparison finds no mismatch
- **THEN** the cache stays `off` until the rollback reset, or until the vault lies on another volume that passes the probe

#### Scenario: A remount does not clear a mismatch record

- **WHEN** a mismatch record exists for a vault on a network, FUSE or USB mount, and a remount or a replug gives the vault root a new device number
- **THEN** no probe runs, because the state folder lies on another volume
- **AND** the cache stays `off` until the rollback reset

### Requirement: A stale listing lasts at most one reconcile interval plus one comparison pass

Where the probe passes but a change does not move its folder's times, as on a FUSE or cloud-drive mount, a corpus read SHALL serve a stale listing for at most one reconcile interval plus one comparison pass, until the next comparison finds the mismatch. Where no watcher runs, the first corpus read after an idle gap MAY serve a listing that no comparison has checked for longer than that, and the change adds no lease.

#### Scenario: A remote change on a mount that passed the probe

- **WHEN** a change made on another machine adds an entry to an owned folder without moving its times
- **THEN** a corpus read within one reconcile interval plus one comparison pass can miss the entry
- **AND** after the next comparison the cache is `off` and the read lists the entry

#### Scenario: The first read after an idle gap with no watcher

- **WHEN** no watcher runs, the vault was idle for longer than one reconcile interval, and a change that does not move its folder's times then lands in an owned folder
- **THEN** the first corpus read after the gap may serve the stale listing, and it starts the comparison that finds the mismatch

### Requirement: The sweep's owned walk feeds the cache's comparison

The sweep's owned walk SHALL hand each owned folder's listing to the listing cache's comparison when one is given. The importer's judgements, rows and report SHALL NOT change.

#### Scenario: The importer is unchanged

- **WHEN** a sweep runs with the cache's comparison on a vault with dot-named folders, conflict copies, reserved families and collection layers
- **THEN** the importer's report and rows equal those of a sweep without the comparison

### Requirement: Store status says the listing cache's state

The serving process SHALL write the listing cache's state to `store_meta` when the state changes and after each whole comparison. Store status SHALL show it from any process: the state and reason, the probe's outcome, the last whole comparison and mismatch, the entries held, whether the cap is reached, the hits and misses, and the as-of time. Each value SHALL show as unknown before its first measurement, never as 0. A status command SHALL NOT report its own process's cache as the vault's state.

#### Scenario: Status after a mismatch

- **WHEN** the cache turned `off` after a mismatch
- **THEN** status shows `off`, the mismatch as its reason, and the time of the mismatch

#### Scenario: Status from the CLI names the serving process

- **WHEN** a CLI process runs store status while the service's cache is on
- **THEN** it shows the service's state with the record's as-of time
- **AND** it states that the CLI's own reads take no cache

#### Scenario: Status at the cap

- **WHEN** a vault's cache has reached its cap
- **THEN** status shows "cap reached" with its as-of time

#### Scenario: Status when no serving process has written a record

- **WHEN** store status runs and no process has written a listing cache record
- **THEN** it shows each value as unknown
