## ADDED Requirements

### Requirement: The listing cache serves listings only when the premise is proven

The listing cache SHALL serve a listing only in the `on` state. It SHALL start `unproven` for a vault, and turn `on` after a startup probe passes or after a whole comparison finds the premise holding. The probe SHALL run only in the vault's machine-local state folder, when that folder is writable and on the vault's volume. It SHALL never write into the vault. A failed probe SHALL turn the cache `off`.

#### Scenario: A filesystem whose folder times do not move

- **WHEN** the startup probe creates and removes an entry and the folder's key does not move
- **THEN** the cache turns `off` with the probe's reason
- **AND** every corpus read lists every folder as today

### Requirement: A comparison turns the listing cache off on a mismatch

A comparison SHALL find a mismatch when an owned folder's names differ from its cached listing while its stats before and after the listing equal the cached key, the cached listing is not racy, and its modification time is older than the racy window. On any mismatch the cache SHALL turn `off` for that vault and record the mismatch, and every read SHALL list every folder as today. A later process SHALL honour the record: its probe alone SHALL NOT turn the cache on.

#### Scenario: The sweep finds a frozen folder

- **WHEN** an owned folder gains an entry without its modification time moving, and the periodic sweep lists it
- **THEN** the comparison finds a mismatch and the cache turns `off` for that vault
- **AND** the next corpus read lists the new entry

#### Scenario: No probe target

- **WHEN** the vault's machine-local state folder lies on another volume
- **THEN** the cache stays `unproven` and reads list every folder as today until a whole comparison finds the premise holding

#### Scenario: A process without a sweep still compares

- **WHEN** no sweep has compared within one reconcile interval
- **THEN** the next corpus read lists every owned folder and compares each with the cache

### Requirement: The sweep's owned walk feeds the cache's comparison

The sweep's owned walk SHALL hand each owned folder's listing to the listing cache's comparison when one is given. The importer's judgements, rows and report SHALL NOT change.

#### Scenario: The importer is unchanged

- **WHEN** a sweep runs with the cache's comparison on a vault with dot-named folders, conflict copies, reserved families and collection layers
- **THEN** the importer's report and rows equal those of a sweep without the comparison

### Requirement: Store status says the listing cache's state

The serving process SHALL write the listing cache's state for the vault to `store_meta` when the state changes and after each whole comparison. Store status SHALL show that record from any process: the state and its reason, the probe's outcome, the last whole comparison and mismatch, the entries held, and the as-of time. Each value SHALL show as unknown before its first measurement, never as 0. A status command SHALL NOT report its own process's cache as the vault's state.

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
