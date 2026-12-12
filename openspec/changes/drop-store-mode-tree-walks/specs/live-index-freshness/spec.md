## ADDED Requirements

### Requirement: The listing cache serves listings only when the premise is proven

The listing cache SHALL serve a corpus listing only in the `on` state. It SHALL start `unproven` for a vault, and turn `on` after a startup probe passes or after a whole comparison finds the premise holding. The probe SHALL run only in a dedicated subfolder of the vault's machine-local state folder, never in the vault, when that folder is writable and on the vault's volume, once the subfolder's modification time is older than the racy window. A failed probe SHALL turn the cache `off`.

#### Scenario: A filesystem whose folder times do not move

- **WHEN** the startup probe creates and removes an entry and the folder's key does not move
- **THEN** the cache turns `off` with the probe's reason
- **AND** every corpus read lists every folder as today

### Requirement: The existing users of the listing cache obey its off state

The full listings that the artifact census and `vault_listing` read SHALL obey the same guard as the corpus listings. They SHALL serve cached listings in `unproven` and `on`, as today, and SHALL list every folder in `off`.

#### Scenario: The egress census on a frozen filesystem

- **WHEN** the cache is `off` for a vault
- **THEN** the artifact census and `vault_listing` list every folder and keep their output

### Requirement: A comparison turns the listing cache off on a mismatch

A comparison SHALL find a mismatch when an owned folder's names differ from its cached listing while its stats before and after the listing equal the cached key, the cached listing is not racy, and its modification and change times are older than the racy window. On any mismatch the cache SHALL turn `off` for that vault and record the mismatch, and every read SHALL list every folder as today. A later process SHALL honour the record: its probe alone SHALL NOT turn the cache on.

#### Scenario: The sweep finds a frozen folder

- **WHEN** an owned folder gains an entry without its modification time moving, and the periodic sweep lists it
- **THEN** the comparison finds a mismatch and the cache turns `off` for that vault
- **AND** the next corpus read lists the new entry

#### Scenario: No probe target

- **WHEN** the vault's machine-local state folder lies on another volume
- **THEN** the cache stays `unproven` and reads list every folder as today until a whole comparison finds the premise holding

#### Scenario: A process without a sweep still compares

- **WHEN** no sweep has compared within one reconcile interval in the serving process
- **THEN** the serving process lists every owned folder off the request path and compares each with the cache
- **AND** requests keep their cached reads meanwhile

### Requirement: A stale listing lasts at most one reconcile interval

Where the probe passes but a change does not move its folder's times, as on a FUSE or cloud-drive mount, a corpus read SHALL serve a stale listing for at most one reconcile interval, until the next comparison finds the mismatch.

#### Scenario: A remote change on a mount that passed the probe

- **WHEN** a change made on another machine adds an entry to an owned folder without moving its times
- **THEN** a corpus read within one reconcile interval can miss the entry
- **AND** after the next comparison the cache is `off` and the read lists the entry

### Requirement: The sweep's owned walk feeds the cache's comparison

The sweep's owned walk SHALL hand each owned folder's listing to the listing cache's comparison when one is given. The importer's judgements, rows and report SHALL NOT change.

#### Scenario: The importer is unchanged

- **WHEN** a sweep runs with the cache's comparison on a vault with dot-named folders, conflict copies, reserved families and collection layers
- **THEN** the importer's report and rows equal those of a sweep without the comparison

### Requirement: Store status says the listing cache's state

The serving process SHALL write the listing cache's state for the vault to `store_meta` when the state changes and after each whole comparison. Store status SHALL show that record from any process: the state and its reason, the probe's outcome, the last whole comparison and mismatch, the entries held, its hits and misses, and the as-of time. Each value SHALL show as unknown before its first measurement, never as 0. A status command SHALL NOT report its own process's cache as the vault's state.

#### Scenario: Status after a mismatch

- **WHEN** the cache turned `off` after a mismatch
- **THEN** status shows `off`, the mismatch as its reason, and the time of the mismatch

#### Scenario: Status from the CLI names the serving process

- **WHEN** a CLI process runs store status while the service's cache is on
- **THEN** it shows the service's state with the record's as-of time
- **AND** it states that the CLI's own reads start with an empty cache

#### Scenario: Status when no serving process has written a record

- **WHEN** store status runs and no process has written a listing cache record
- **THEN** it shows each value as unknown
