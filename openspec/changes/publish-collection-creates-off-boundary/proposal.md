## Why

A served collection create commits its collection and a pending intent, then copies the in-vault replica under the vault boundary with a fixed 30 s deadline before it installs the marker. While the create is pending, the store withdraws admission, so every write of the vault refuses. The store thread resumes the create about once a second, and each resume holds the vault boundary for up to that deadline again. When the host is loaded and a full copy of the store takes longer than the deadline, no resume finishes. Writes then stay refused until the load drops.

The coalesced publisher already copies the replica outside the vault boundary (A9), but it also stops each copy at a fixed 30 s deadline. A same-instance re-admission meets the same limit: a copy that does not finish refuses the admission with `COLLECTION_STORE_FLUSH_PENDING`, and each retry holds the boundary again.

## What Changes

- A routine create keeps its admitted tenure. A routine create adds a collection to a store whose fence is enrolled and whose marker exists, supersedes no store, and runs in the admitted store instance. Other writes commit, and reads, title lookups included, go on.
- A request for the new collection refuses with the code of what it waits for. It gets `COLLECTION_STORE_BUSY` while a copy can finish, and `COLLECTION_STORE_PUBLICATION_HELD` with the owner's step while kept entries hold publication. After a failed cutover, it gets that failure's own code.
- The create request keeps one short publication attempt under the vault boundary, so a create on a small store still finishes in its own request. The request's whole hold stays below the vault's mutation timeout. After that attempt, the coalesced publisher copies outside the boundary and off the store thread.
- A resent pending create makes no publication attempt. It finishes the create when the replica covers it, and otherwise answers pending at once. The pending answer says that the caller need not resend.
- The coalesced copy has no fixed 30 s deadline. It ends when it publishes, when the lease is lost, when the service stops, when an orderly publication needs the vault alone, or at a named runaway ceiling of minutes. While the copy holds the oldest snapshot, the store thread does not attempt a truncating checkpoint, so reads go on.
- The store thread checks the recorded publication facts before it takes the vault boundary. It cuts over only when the installed replica covers the create, with the current lease epoch and intent digest, and no publication is past its staging phase. The cutover copies nothing, never stops a copy and never records divergence.
- An adopter or a restore finishes a routine create when the marker is the create's expected marker, because every replica published during the create carries it.
- A same-instance re-admission whose copy only ran out of time is admitted, as a held publication already is. Any other copy failure, a new store instance or lineage, and a replica that lacks an import original still wait for publication.
- The rule that an empty stage does not hold publication becomes a requirement.
- The stopgap's growing retry wait and growing deadline for a pending create leave the routine create path once this ships.

A first enrolment, a create that supersedes a store, and a create in a new store instance or lineage keep the token-bound bootstrap state and publish before admission. The release, stop and export flushes and the served import's finish keep their orderly copy under the boundary. The design gives the reason for each.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `structured-collections`: nine ADDED requirements. A routine create keeps the admitted tenure, waits only for its own collection, copies outside the boundary, installs its marker only at a covering replica, and recovers from each crash point and on restore. The coalesced copy ends only on a named event and does not close the reader gate. An empty stage does not hold publication. A same-instance re-admission does not wait for a copy that only ran out of time. The requirements that narrow the bootstrap sentence or the interrupted-publication scenario of `move-structured-collections-to-sqlite` name that text. The design explains this placement.

## Impact

- Code:
  - `collection_store/admission.py`: create, replay, resume, cutover, re-admission settlement and routed store.
  - `collection_store/runtime.py`: coalesced publisher ceiling, create tick, checkpoint deferral and the served create's text.
  - `collection_store/replica.py`: a typed time-limit outcome, the cancellation check in the private copy, and the coverage read.
  - `collection_store/ownership.py`: the pending create's participants with a `check`.
  - `collection_store/takeover.py`: adoption of a replica that carries a routine create.
  - `collection_store/preview.py`: the refusal for a pending collection.
- Tests: service tests for the served create, a resend, a restart, repeated stopped copies, adoption of a replica that carries a create, and reads during a long copy. The existing missed-deadline create test changes to the new contract.
- Operations: a drill on a production-sized disposable store measures the request's hold, the cutover's hold and the copy's effect on reads. Its numbers stay in private evidence.
- Other changes: none edited. `move-structured-collections-to-sqlite` stays closable on its shipped evidence. Its A5 dark-tranche steps 2, 4 and 5 stay as its record, and this design states which of them a routine create no longer follows.
