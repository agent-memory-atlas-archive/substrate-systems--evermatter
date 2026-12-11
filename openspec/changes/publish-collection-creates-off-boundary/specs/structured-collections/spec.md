## ADDED Requirements

### Requirement: A routine collection create keeps the admitted tenure

A routine collection create SHALL keep the vault's admitted store tenure. A create is routine when its intent kind is `create`, the coordinator fence is enrolled, the intent records the marker that it expects, it supersedes no store, and it runs in the admitted store instance. A first enrolment, a create that supersedes a store, and a create in a new store instance or lineage SHALL keep the token-bound bootstrap state until initial publication is durable.

#### Scenario: A routine create leaves the tenure admitted

- **WHEN** a routine create commits its collection and its intent
- **THEN** the tenure stays admitted, and its head reporting and renewal go on

#### Scenario: A non-routine create keeps the bootstrap state

- **WHEN** a create enrols the first store, supersedes a store, or starts a new store instance or lineage
- **THEN** the token-bound bootstrap state holds ordinary checkout until its initial publication is durable, as before

### Requirement: Only the pending collection waits for its create

While a routine create is pending, a request for the new collection SHALL refuse with `COLLECTION_STORE_BUSY` and say that its publication is finishing. Every other collection write and page write SHALL commit, and reads SHALL go on. Another create SHALL refuse with `COLLECTION_STORE_BUSY` before it writes. A served import, an export and a migration SHALL refuse with their pending-operation codes before they write. No view file of the new collection SHALL exist.

#### Scenario: Other writes commit while a create publishes

- **WHEN** a routine create is pending and its replica copy runs
- **THEN** an append to an existing collection and a page save each commit
- **AND** a request for the new collection refuses with `COLLECTION_STORE_BUSY`, and no view file of it exists

#### Scenario: A second create waits for the first

- **WHEN** a create request arrives while a routine create is pending
- **THEN** it refuses with `COLLECTION_STORE_BUSY` before it writes, and the first create's intent is unchanged

#### Scenario: Another collection operation waits for the create

- **WHEN** a served import, an export or a migration starts while a routine create is pending
- **THEN** it refuses with its pending-operation code before it writes

#### Scenario: The owner can still narrow the slice

- **WHEN** the owner's narrowing rollback runs while a routine create is pending
- **THEN** it rechecks the create's fence and marker binding and disables the slice, as it does today
- **AND** the create waits until the owner enables the slice again

### Requirement: A create's replica copy runs outside the vault boundary

The create request SHALL make at most one publication attempt under the vault boundary, bounded by its request deadline. After that attempt, the coalesced publisher SHALL copy the replica outside the vault boundary and off the store thread, and SHALL start without waiting for its coalescing interval. The store thread SHALL check whether the published replica covers the create without the vault boundary, with a constant number of indexed reads.

#### Scenario: A large store's create answers pending

- **WHEN** a routine create's attempt under the vault boundary cannot publish a covering replica within the request deadline
- **THEN** the create answers `pending`, and the coalesced publisher starts its next copy at once

#### Scenario: A small store still finishes in its own request

- **WHEN** a routine create's attempt under the vault boundary publishes a covering replica within the request deadline
- **THEN** the request cuts over and answers that the collection is created

#### Scenario: A replica that does not cover the create leaves the marker unchanged

- **WHEN** the installed replica's head is before the create's transaction
- **THEN** the store thread leaves the marker without the new collection and takes no vault boundary
- **AND** a later covering publication lets the cutover go on

### Requirement: The marker names a new collection only at a covering replica

The marker SHALL name a routinely created collection only when the published head is in the live chain and at or after the create's transaction, the published lease epoch and intent digest match the live store, and the installed replica's bytes hash to the recorded digest. The cutover SHALL hold the vault boundary only for indexed reads, one hash of the installed replica, the marker replacement and the intent cleanup. It SHALL NOT copy the store or walk the chain from genesis.

#### Scenario: The marker waits for a covering replica

- **WHEN** the coalesced publisher installs a replica whose head is at or after the create's transaction, with the current lease epoch and intent digest
- **THEN** the store thread cuts over: the marker names the new collection, its views are published and its intent is cleared
- **AND** at the moment of the marker replacement, the installed replica contains the create's transaction

#### Scenario: A replica with stale bookkeeping does not cover the create

- **WHEN** the installed replica's lease epoch, intent digest or bytes do not match the live store's record
- **THEN** the cutover leaves the marker unchanged and the create stays pending

### Requirement: A pending create recovers from each crash point

A crash at any step of a routine create SHALL leave a marker that lacks the new collection, or an installed replica that carries it. A restart on the same host SHALL re-admit the tenure and finish the create. An adopter on another host SHALL finish the create or refuse it with a pending code.

#### Scenario: A crash before a covering copy

- **WHEN** the service stops after the create's transaction commits and before any replica covers it
- **THEN** both the marker and the installed replica lack the new collection
- **AND** a restart on the same host re-admits the tenure, writes to other collections commit, and the store thread finishes the create
- **AND** an adopter on another host refuses with `COLLECTION_STORE_SYNC_PENDING` while the recorded head is past the replica, or else adopts a marker and a replica that both lack the new collection

#### Scenario: A crash during the outside copy

- **WHEN** the service stops while the coalesced publisher copies the replica
- **THEN** the previous installed replica and the marker are unchanged
- **AND** the copy leaves at most its own stage, which the next owner proves and retires, and an empty stage does not hold publication

#### Scenario: A crash after a covering replica, before the marker

- **WHEN** the service stops after a covering replica is installed and before the marker names the new collection
- **THEN** a restart on the same host re-admits the tenure and the store thread cuts over
- **AND** an adopter on another host refuses with `COLLECTION_STORE_SYNC_PENDING`, because the replica carries an unfinished create

#### Scenario: A crash during the marker replacement

- **WHEN** the service stops while it replaces the marker
- **THEN** the marker is either the previous marker or the new one, and never absent
- **AND** recovery goes on from the marker that it finds

#### Scenario: A crash after the marker, before the intent cleanup

- **WHEN** the service stops after the marker names the new collection and before the intent is cleared
- **THEN** the installed replica carries the new collection and the intent
- **AND** recovery sees that the marker admitted the collection, clears the intent and publishes the views
- **AND** an adopter whose marker is the intent's target adopts and clears the intent

#### Scenario: A lost lease during the create

- **WHEN** the lease is lost while a routine create is pending
- **THEN** the copy stops, its stage stays for the next owner's recovery to prove, and the marker is unchanged
- **AND** the next owner finishes or refuses the create by the scenarios above

### Requirement: The coalesced replica copy ends only on a named event

The coalesced publisher SHALL NOT stop a replica copy at a fixed deadline of seconds. A copy SHALL end only when it publishes, the lease is lost, the service stops or the token changes, an orderly publication in the same process needs the vault alone, or a runaway ceiling of minutes passes. The code SHALL name the ceiling with the reason for its value. A failed attempt SHALL NOT lengthen the next attempt's limit.

#### Scenario: A large store publishes on a loaded host

- **WHEN** a full copy of the store takes longer than the request deadline but less than the runaway ceiling
- **THEN** the coalesced publisher installs the replica
- **AND** writes commit during the copy, apart from the brief witnessed steps under the vault boundary

#### Scenario: An orderly publication stops the outside copy

- **WHEN** an orderly publication in the same process waits for the vault alone while the coalesced publisher copies
- **THEN** the outside copy stops and retires its stage, and the orderly publication runs

### Requirement: Stopped replica copies leave no kept workspace

A stopped coalesced copy SHALL retire its own stage while the coordinator confirms the lease. Repeated stopped copies SHALL NOT leave workspace entries that hold publication.

#### Scenario: Repeated stopped copies leave no kept workspace

- **WHEN** several coalesced copies stop part way through their fill while the lease holds
- **THEN** no workspace entry remains that holds publication, and the next copy starts

### Requirement: A same-instance re-admission does not wait for its replica copy

When a same-instance re-admission's replica copy does not finish, the takeover SHALL confirm the lease for its token and then admit the tenure, as it admits a held publication. It SHALL mark the coalesced publisher due. An adoption, a continuation of a foreign lineage and a new store instance SHALL still wait for durable publication. So SHALL a replica that lacks an import original, a diverged replica and lost custody.

#### Scenario: A restart re-admits while the copy runs

- **WHEN** the service restarts in the same store instance and the replica copy does not finish within the admission's attempt
- **THEN** the tenure is admitted, writes commit, and the coalesced publisher completes the copy later

#### Scenario: A new tenure still waits for publication

- **WHEN** an adoption or a continuation of a foreign lineage cannot finish its replica copy
- **THEN** it refuses with `COLLECTION_STORE_FLUSH_PENDING` and ordinary checkout stays refused

#### Scenario: A replica that lacks an import original still waits

- **WHEN** a same-instance re-admission's copy does not finish and the installed replica lacks an import original that the live store holds
- **THEN** the re-admission refuses until publication carries that original
