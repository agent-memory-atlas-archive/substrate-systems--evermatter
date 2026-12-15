## ADDED Requirements

### Requirement: Read tools report against their observed bars

The request latency contract SHALL hold per-span CPU budgets for the hot read spans and a threshold for `activation-observed`. A span's budget SHALL hold the total CPU of all spans of that name within one call. The latency watch SHALL report each read tool's observed percentiles against `watch-ordinary`, `watch-deep` or `activation-observed`, and each hot span's per-call CPU against its budget, for every door that serves the read tools.

#### Scenario: A read runs while background work runs

- **WHEN** a read tool answers on a service whose background work is running
- **THEN** the call ledger records the call's wall time, its own CPU and its waits
- **AND** the latency watch compares the tool's percentiles with its bar and each hot span's per-call CPU with its budget, and names a miss

### Requirement: The store thread does not wait for a resolver build

A store-thread commit hook SHALL wait for the resolver lock only up to a short bound, then leave the recall resolver for its next reader. Time spent acquiring a lock through the request budget's audited lock acquisition SHALL NOT count toward the derivation's cost per page. Other time off the store thread's CPU SHALL count.

#### Scenario: A resolver rebuild holds the lock when a save commits

- **WHEN** a save commits while another thread holds the resolver lock for a whole-vault build
- **THEN** the store thread's commit hook returns once the short bound passes
- **AND** the next save on the store thread does not wait for the resolver rebuild

#### Scenario: A reader holds the resolver lock briefly when a save commits

- **WHEN** a save commits while a reader holds the resolver lock for less than the bound
- **THEN** the store thread's commit hook moves the resident resolver
- **AND** the next reader gets a resolver that holds the saved page without a whole-vault rebuild

### Requirement: The sweep re-reads only what moved

The periodic store sweep SHALL skip opening a file when its walk matches the version that it last recorded. It SHALL record a version only if the walk reports reliable change time and the held read matches the walk. Both modification time and change time SHALL predate the hash by more than the settling window. The sweep SHALL still compare every path with the store's known hashes and held deletes. It SHALL hash all files at least once a day.

#### Scenario: Creation time cannot reveal an edit

- **WHEN** the walk reports creation time in place of change time
- **THEN** the sweep hashes the file on every pass

#### Scenario: An unchanged page is not opened

- **WHEN** a sweep walks a page whose stat matches its recorded version
- **THEN** the sweep does not open the page
- **AND** a stored change or a held delete for that path is still found

#### Scenario: A write in the same clock tick as the hash is not trusted

- **WHEN** a page is written in the same clock tick as the sweep hashes it, and its size does not change
- **THEN** the sweep records no version for it
- **AND** the next pass opens and hashes it again

#### Scenario: An edit that keeps every field is caught by the daily pass

- **WHEN** a page's bytes change while every field of its version stays the same
- **THEN** the next daily full-hash pass settles the difference

### Requirement: A busy boundary does not end a sweep's follow-up

A busy vault boundary in the sweep's media recovery SHALL leave that step's work for its next run, and SHALL NOT stop the pass's import follow-up, comparison finish, census or binding recovery.

#### Scenario: A maintenance job holds the boundary at the end of a sweep

- **WHEN** the sweep's media recovery meets a busy boundary
- **THEN** the pass completes its follow-up
- **AND** the media recovery runs again on a later pass

### Requirement: The catalogue advance folds only the changed pages

In store mode, the context catalogue's advance SHALL fold the pages that the store's change log names since its last fold, including deleted and moved pages. It SHALL fall back to a whole-vault fold, and log the trigger, when the log cannot name the changed pages, when more pages changed than its limit, when the registry, the overlay, the policy or the store lineage changed, or when the catalogue's tags are not yet filled.

The managed service SHALL advance the store catalogue in the vault's background job. That job SHALL publish the audit point only after it commits the rows. It SHALL refresh membership when the graph changes, even when the change log names no page.

#### Scenario: A request holds an older snapshot

- **WHEN** a request detects a stale store catalogue and another write has already advanced the store past its snapshot
- **THEN** the request reports lag and leaves the fold to the background job
- **AND** the job reads the newer write from its own snapshot

#### Scenario: A relationship changes without a page edit

- **WHEN** a commit adds a membership relationship without editing either page
- **THEN** the next background fold reflects the new membership without a whole-vault fold

#### Scenario: A page is deleted

- **WHEN** a page is deleted after the catalogue's last fold
- **THEN** the next advance removes the page from the catalogue without a whole-vault fold

#### Scenario: The policy changes

- **WHEN** the governance policy changes after the catalogue's last fold
- **THEN** the next advance folds the whole vault and logs that the policy changed
