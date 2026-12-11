## Context

This design moves the replica copy of a routine collection create off the vault boundary. It reuses the coalesced publisher (A9) that already publishes ordinary writes. See `proposal.md` for the problem.

The current code path, verified against `main`:

- `admission.create_new` and `admission.resume_local` hold `manager.consistency_guard`, the vault boundary, across `_resume_locked`.
- `_resume_locked` calls `_publish_current_epoch`. That function sets `deadline = time.monotonic() + 30` and runs the orderly `replica.publish_replica` under the boundary, which `_alone` serialises against any concurrent copy.
- A durable create intent withdraws admission in two places: the `finally` of `create_new` and the start of `_resume_locked` set `runtime._admitted_token = None`. `reporting_ready` then fails, every checkout falls to the takeover path, and `_routed_store` refuses with "a collection create is still publishing".
- `StoreServer._create_tick` runs on the store thread and calls `resume_local` again one idle interval after each `pending` result.
- The coalesced publisher, `runtime._Publisher.tick`, calls `manager._publish_collection_store(token, deadline=now + 30, ...)`. That call reaches `replica.publish_replica_concurrently`, which copies a pinned snapshot outside the boundary and holds the boundary only for two brief witnessed steps. The deadline still stops the outside copy after 30 s. `tick` runs only while `reporting_ready(token)` holds, so it never runs while a create has withdrawn admission.
- `_install_marker` requires `chain.verify_store_chain(writer.connection) == current`, the head that the publication reached. The function recomputes every head from genesis. `_resume_locked`, `_recover_create` and `_publish_current_epoch` each run the same walk under the boundary.
- `_settle`, for a same-instance re-admission (action `admit`), admits when publication is `held` and the replica lacks no import original. It refuses `retry_pending` as `COLLECTION_STORE_FLUSH_PENDING`.

The urgent stopgap on a separate fix retires a workspace whose only entry is its own empty stage. It also refuses a create before it writes while kept entries hold publication, names the owner's step while such a hold stands, and backs off a pending create's resume with a wait that doubles up to a cap. This change keeps the first three behaviours and replaces the growing wait on the routine create path.

## Goals and non-goals

Goals:

- While a routine create is pending, only its own collection waits. Other writes commit and reads go on.
- The outside copy finishes on a loaded host, however long the copy takes below a runaway ceiling.
- The marker never names a collection that the installed replica lacks.
- The cutover holds the vault boundary for a constant number of indexed reads and one hash of the installed replica.
- A same-instance re-admission never waits on a copy that cannot finish.

Non-goals:

- A first enrolment, a supersede, or a create in a new store instance or lineage. Each still publishes under the boundary before admission. None of them has an admitted tenure whose writes it would hold.
- The release, stop and export flushes, and the served import's finish (see Deferred).
- A smaller or incremental replica.

## Placement of the delta

The requirement that this change narrows is "Collection store snapshots are consistent and portable". Its bootstrap sentence reads: "Before admission, a token-bound bootstrap state SHALL ... prevent ordinary checkout ... until that evidence is reconciled with the validated local chain and initial publication is durable." That requirement is not in `openspec/specs`: the active change `move-structured-collections-to-sqlite` adds it. Three placements were possible:

1. Edit the active change. Rejected: its requirement and design would describe behaviour that has not shipped, so it could no longer close on its shipped evidence.
2. Put a MODIFIED block of that requirement in this change. Rejected: the block must copy the whole requirement, about a hundred lines of text and scenarios that the active change still edits. This change could also archive only after that change archives, so a task-complete change would wait as archive debt.
3. Put ADDED requirements in this change. Chosen.

The ADDED requirements read together with the existing text in either archive order. The bootstrap sentence opens with "Before admission" and ends at "initial publication". A routine create runs inside a tenure that is already admitted, so it never enters that state. The sentence keeps its full force for the cases that attach a runtime: a first enrolment, a supersede, and a new store instance or lineage. The same requirement's scenario "Interrupted replica publication is recoverable" already admits a same-instance re-admission while kept entries hold the replica. This change extends that exception to a copy that does not finish. Each new requirement names the cases that it covers and the cases that keep the bootstrap state.

The design of the active change records the earlier dark create tranche as a numbered sequence (§16 A5). For a routine create, this design replaces three of its steps:

- Step 2: the token-bound bootstrap state no longer gates a routine create, because its tenure stays admitted (D1).
- Step 4: "publish through the current validated head" becomes one orderly attempt, then the coalesced publisher outside the boundary (D2, D3).
- Step 5: "recheck ... current head" becomes the covering-head check (D5).

The record stays as written, because it describes the earlier checkpoint.

Found while placing the delta: the active change `add-collection-query-engine` carries a MODIFIED block of the same requirement that predates the A5 revision. It lacks the bootstrap and marker installation text. That is existing debt in that change, which this change does not touch.

## Decisions

### D1. A routine create keeps the tenure admitted

A create is routine when its intent kind is `create`, the coordinator fence is enrolled, the intent has an `expected_marker`, it has no `supersedes`, and the store instance equals the instance that the tenure admitted.

For a routine create, `create_new` and `_resume_locked` no longer clear `_admitted_token`. Under the boundary, the request commits the collection and its intent as before. It then runs the existing preparation checks: `_recover_create`, `_verify_acquisition`, the compatibility descriptor, the SQLite-only floor and `_require_create_file_ownership`. The tenure's head reporting and renewal go on, because they ran before the create and nothing about them changed.

A non-routine create keeps today's path. It clears admission and publishes before its marker.

### D2. The request keeps one orderly attempt

After its preparation, the request makes one call to `_publish_current_epoch`, under the boundary, with its 30 s deadline. If that attempt publishes a head that covers the create, the request cuts over (D5) and answers that the collection is created. Otherwise it answers `pending` and tells the coalesced publisher to make its next attempt now. It does not wait for the coalescing interval.

The served request runs on the store thread. Waiting there for the outside copy would stall every queued store request, as the boundary does. One bounded attempt keeps a create on a small store finishing in its own request.

### D3. The outside copy has a runaway ceiling, not a 30 s deadline

`_Publisher.tick` passes a named ceiling of minutes in place of `now + 30`. A one-line comment says that the ceiling stops only a runaway copy, and that a short deadline never lets a large store publish on a loaded host. The copy already stops on these events:

- a lost lease (its `lease` callback);
- a service stop or a token change (`cancelled`);
- an orderly publication in the same process that needs the vault alone (`_Serial.waiters`).

A copy that stops must retire its own stage while the coordinator confirms the lease. After a lost lease, the stage stays for the next owner, whose recovery proves and retires it. A copy that stops before it writes can leave an empty stage, and the stopgap's empty-stage retirement removes it. With the ceiling in place, a stopped copy becomes the common case on a loaded host, so T3 proves that repeated stops leave no kept workspace. The deadline does not double after a failure. The publisher's existing pause between failed attempts stays.

This change builds on the stopgap's empty-stage retirement and its refusal before a create writes. If either has not merged when implementation starts, the implementation carries it.

### D4. The store thread checks coverage with indexed reads

For a routine create, `_create_tick` reads the published head from `store_meta` and the commit sequence of the create's transaction, through the head reader. It holds no boundary. It calls the cutover only when the published head's sequence is at or after the create's. Otherwise it returns after the idle interval. A copy that is still running is not a failure, so nothing backs off.

A failed cutover backs off at the retry interval. Examples are a marker conflict, lost custody or a fence change. A non-routine create keeps its orderly resume and the stopgap's capped back-off, because each of its resumes still holds the vault boundary.

### D5. The cutover checks a covering head, not the live head

Under the boundary, the routine cutover checks these conditions:

1. The token, the fence binding and the marker preimage are as `_install_marker` checks them today.
2. The published head is in the live chain. `admission.holds_head` checks it with one indexed read of `txns`.
3. The published head's sequence is at or after the create transaction's sequence.
4. The published bookkeeping is current: its lease epoch and intent digest match the live store (`replica._published_metadata_current`).
5. The installed replica's bytes hash to the recorded digest (`settle_installed`).

The cutover then installs the marker, publishes the new collection's views and clears the intent in one transaction, as today. It replaces each `verify_store_chain` walk with lookups of the two heads that it relies on: the published head and the create's transaction. This tenure verified the chain at admission, and only its own writer has appended to the chain since then.

### D6. Only the new collection waits

While a routine create is pending:

- A request for the new collection refuses with `COLLECTION_STORE_BUSY`, and the refusal says that the collection's publication is finishing. With the tenure admitted, `preview.selected_writer` would otherwise refuse that request as `COLLECTION_STORE_UNAVAILABLE`, which hides the reason. It refuses as it does for a served import's finish, with a create's text.
- Another create refuses with `COLLECTION_STORE_BUSY` before it writes. The store holds one intent at a time. Today a different request gets the non-retryable `COLLECTION_STORE_CREATE_CONFLICT`.
- A served import apply, an export and a migration refuse before they write, through their existing pending-intent checks.
- The owner's narrowing rollback keeps its existing pending-create path. It rechecks the create's fence and marker binding, then disables the slice. The create tick does not resume while the slice is disabled, so the create waits until the owner enables the slice again.
- No view of the new collection appears before the marker names it. Today the cutover publishes those views after the marker. With the tenure admitted, the store thread's view pass keeps running during the create, so it must skip each collection whose create is pending. T1 checks that no view file exists.

The served create's `collection_publication_pending` warning says that only requests for this collection refuse, and that other reads and writes go on.

### D7. A restart with a routine create pending re-admits the tenure

`_routed_store` no longer refuses a same-instance takeover because a routine create is pending. The re-admission admits every collection except the new one, and the store thread finishes the create (D4, D5). A pending non-routine create keeps today's refusal until it finishes.

### D8. A same-instance re-admission admits when its copy does not finish

In `_settle`, for action `admit` only, a `retry_pending` publication admits as `held` does. Under the report lock it calls `session.require(token)` and `record_admission`. It keeps the existing guard: a replica that lacks an import original refuses. It then marks the publisher due now. The live store runs ahead of the replica, as it does between coalesced publications.

These outcomes keep their refusals:

- `adopt` and `continue`, because the replica must carry a new tenure's lineage;
- `diverged` and `custody_unverified`;
- a lost lease, through `session.require(token)`.

## Crash table

The invariant: the marker names the new collection only after the installed replica covers it. Each crash point therefore leaves one of two states. In the first, the marker lacks the collection. In the second, the replica carries it.

| Crash point | Marker | Installed replica | Same-host restart | Adopter on another host |
| --- | --- | --- | --- | --- |
| After the create commits, before a covering copy | lacks it | lacks it | re-admits the tenure (D7), the publisher copies, the tick cuts over | refuses `COLLECTION_STORE_SYNC_PENDING` while the recorded head is past the replica; otherwise adopts a replica and a marker that both lack it, the A9 publish window |
| During the outside copy | lacks it | the previous replica | as above; the partial stage is retired or proved as D3 says | as above |
| After a covering replica is installed, before the marker | lacks it | carries it and the intent | re-admits; the tick sees coverage and cuts over | refuses `COLLECTION_STORE_SYNC_PENDING`: the replica carries an unfinished create |
| During the marker replacement | lacks it or names it, never absent | carries it | goes on from the marker that it finds | refuses, or adopts and finishes |
| After the marker, before the intent cleanup | names it | carries it and the intent | recovery sees the marker admitted, clears the intent and publishes the views | adopts, because the intent's target is the marker, and clears the intent |

The collection store GA uses one hosting node (§0 of `move-structured-collections-to-sqlite`), so the adopter column records behaviour that the existing checks already give.

## Alternatives rejected

- **Stage inside admission.** A copy that runs as an admission step under the boundary makes every write wait for the whole copy, and the hold grows with the store.
- **Let writes through without moving the copy.** The boundary itself blocks writes during an orderly copy. Releasing it during that copy is the A9 publisher that this design reuses.
- **Grow the orderly deadline.** A longer or doubling deadline makes each hold longer, so every write waits through it. No fixed value fits a host whose load keeps rising.
- **Skip publication on a single host.** The replica is the vault's restore and adoption copy, so a marker that names a collection that the replica lacks breaks restore.
- **Delta replica.** A replica of changes only needs a new format, recovery protocol and verification path. The replica must stay one consistent SQLite file.

## Deferred

- **Release, stop and export flushes.** These flushes must reach the live head with nothing committed after it, so they need the vault alone by contract. Each runs once for each orderly event, not once a second. When one fails, the lease expires or the export refuses. Writes of the running tenure do not refuse. A follow-up can copy outside the boundary first, then hold the boundary only to swap when the head has not moved. The drill records the stop flush's hold as evidence for that follow-up.
- **The served import's finish.** It shares `_resume_locked`, but its `served` migration intent records late held files in the transaction that ends the intent. Moving its publication needs its own crash analysis. Its contract is D16 of the active change `make-vault-store-canonical`, which another programme still edits. Its finish also retries at the retry interval, not each second. A follow-up can route it through D4 and D5 once those ship.

## Debt reported, not changed

- The request path still walks the chain from genesis several times under the boundary (`_resume_locked`, `_recover_create`, `_publish_current_epoch`). This change removes the walks from the cutover only.

## Proof plan

The workflow that this change alters is a served create on a store whose copy cannot finish within the request's deadline. The highest-level check is T1.

- **T1.** A service test holds the outside copy's fill on an event. An append to an existing collection and a page save commit while the create is pending. A request for the new collection refuses with `COLLECTION_STORE_BUSY`, and no view file of it exists. After the test releases the event, the create finishes and the marker names the new collection. A spy on the marker replacement checks that the installed replica already contains the create's transaction at that moment.
- **T2.** A restart while the create is pending and the copy is slow. The re-admission admits the tenure, a write to another collection commits before the copy finishes, and the store thread finishes the create. This test also proves D8.
- **T3.** Repeated cancels in the middle of the fill leave no kept workspace. One cancel comes from an orderly waiter and one from a stop.
- **T4.** A new tenure whose copy does not finish still refuses with `COLLECTION_STORE_FLUSH_PENDING`. This catches an admission rule that widens from `admit` to `adopt` or `continue`, which would admit a lineage that the replica lacks.
- **Drill.** On a disposable store of production size, under host load, measure the cutover's hold under the vault boundary and compare it with one hash of the installed replica. Also record the request's orderly attempt and the stop flush. The numbers stay in private evidence. The public record states only whether the cutover's hold stayed within one replica hash and a constant number of reads.

## Risks

- **A long-running outside copy holds one snapshot open.** The write-ahead log then grows until the copy ends. The ceiling bounds that time, and the copy stops at a lost lease or a stop. The drill measures that growth.
- **The cutover's hash grows with the store.** It reads the store but copies nothing, and the drill measures it. If it is too long, the next step is to trust the swap's own verified digest while the installed file's identity and version are unchanged.
- **Kept entries hold publication.** No copy can then cover the create, so the new collection waits until the owner deletes the entries. The stopgap's refusal before a create writes and its owner-step text cover this case. Other writes go on.
