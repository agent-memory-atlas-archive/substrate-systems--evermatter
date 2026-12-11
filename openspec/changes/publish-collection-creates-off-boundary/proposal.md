## Why

A served collection create commits its collection and a pending intent, then copies the in-vault replica under the vault boundary with a fixed 30 s deadline before it installs the marker. While the create is pending, the store withdraws admission, so every write of the vault refuses. The store thread resumes the create about once a second, and each resume holds the vault boundary for up to that deadline again. When the host is loaded and a full copy of the store takes longer than the deadline, no resume finishes. Writes then stay refused until the load drops.

The coalesced publisher already copies the replica outside the vault boundary (A9), but it also stops each copy at a fixed 30 s deadline. A same-instance re-admission meets the same limit: a copy that does not finish refuses the admission with `COLLECTION_STORE_FLUSH_PENDING`, and each retry holds the boundary again.

## What Changes

- A routine create keeps its admitted tenure. A routine create adds a collection to a store whose fence is enrolled and whose marker exists, supersedes no store, and runs in the admitted store instance. Only requests for the new collection refuse, with `COLLECTION_STORE_BUSY`, until it finishes. Other writes commit and reads go on.
- The create request keeps one publication attempt under the vault boundary, with its 30 s deadline, so a create on a small store still finishes in its own request. After that attempt, the coalesced publisher copies outside the boundary and off the store thread.
- The coalesced copy has no fixed 30 s deadline. It ends when it publishes, when the lease is lost, when the service stops, when an orderly publication needs the vault alone, or at a named runaway ceiling of minutes.
- The store thread checks with one indexed read whether the published replica covers the create. It takes the vault boundary only to cut over.
- The marker names the new collection only when the installed replica covers the create's transaction, with the current lease epoch and intent digest, and its bytes match the recorded digest. The cutover walks no chain from genesis and copies nothing.
- While a routine create is pending, another create refuses with `COLLECTION_STORE_BUSY`. A served import, an export and a migration refuse before they write. No view of the new collection appears before the marker names it.
- A same-instance re-admission whose copy does not finish is admitted, as a held publication already is. A new store instance or lineage, and a replica that lacks an import original, still wait for publication.
- The stopgap's growing retry wait for a pending create leaves the routine create path once this ships.

A first enrolment, a create that supersedes a store, and a create in a new store instance or lineage keep the token-bound bootstrap state and publish before admission. The release, stop and export flushes and the served import's finish keep their orderly copy under the boundary. The design gives the reason for each.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `structured-collections`: eight ADDED requirements in three groups. A routine create keeps the admitted tenure, waits only for its own collection, copies outside the boundary, installs its marker only at a covering replica, and recovers from each crash point. The coalesced copy ends only on a named event, and its stopped copies leave no kept workspace. A same-instance re-admission does not wait for its copy. The design explains why these are ADDED requirements beside the bootstrap requirement that the active change `move-structured-collections-to-sqlite` adds.

## Impact

- Code: `collection_store/admission.py` (create, resume, marker installation, re-admission settlement, routed store), `collection_store/runtime.py` (coalesced publisher deadline, create tick, served create text), `collection_store/preview.py` (refusal for a pending collection), `collection_store/replica.py` (coverage read).
- Tests: service tests for the served create, a restart with a pending create, and repeated cancelled copies; the existing missed-deadline create test changes to the new contract.
- Operations: a drill on a production-sized disposable store measures the cutover's hold under the vault boundary. Its numbers stay in private evidence.
- Other changes: none edited. `move-structured-collections-to-sqlite` stays closable on its shipped evidence. Its A5 dark-tranche steps 2, 4 and 5 stay as its record, and this design states which of them a routine create no longer follows.
