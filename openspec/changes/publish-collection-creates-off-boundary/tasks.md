## 1. Review the change before implementation

- [ ] 1.1 Give the proposal, design and spec delta, with the code paths that they cite, to a blind critic. Fix each finding that would change a reader's decision, or answer it on evidence.
      Verify: the critic's verdict is recorded, and each blocking finding is fixed or answered.

## 2. Publish a routine create outside the vault boundary

Write each step's test first where the step changes logic that branches.

- [ ] 2.1 Replace the coalesced publisher's 30 s copy deadline with `PUBLISH_CEILING_SECONDS`, and comment its basis. Pass the cancellation check into the private verification copy. Do not grow the limit after a failure.
      Verify: `test_a_large_store_publishes_past_the_request_deadline` and T3 pass.
- [ ] 2.2 Skip the truncating checkpoint while the publisher's snapshot is the oldest one that holds frames. Keep passive checkpoints.
      Verify: T7 passes.
- [ ] 2.3 Classify a create as routine from its intent, the fence, the expected marker, the absence of a supersede and the admitted store instance. Keep the tenure admitted for a routine create in `create_new` and `_resume_locked`. Keep today's bootstrap path for every other create.
      Verify: `test_a_non_routine_create_keeps_the_bootstrap_state` and T1 pass.
- [ ] 2.4 Bound the create request's attempt so that its whole hold stays below the mutation timeout. Then answer `pending` and mark the coalesced publisher due now. Make a replay of a pending create read coverage and cut over or answer `pending`, with no publication attempt. Say in the `pending` answer that the caller need not resend.
      Verify: `test_a_create_on_a_small_store_finishes_in_its_request`, T1 and T5 pass.
- [ ] 2.5 Read the coverage facts in `_create_tick` without the boundary: the published head, epoch and intent digest, the pending publication's phase and the create's sequence. Cut over only when all of them match. Log a failed cutover and check again after the retry interval.
      Verify: `test_a_replica_that_does_not_cover_the_create_leaves_the_marker` passes.
- [ ] 2.6 Make the routine cutover recheck those facts, the fence, the marker preimage and file ownership, and hash the installed name. Defer on any mismatch: never call `settle_installed`, stop a copy or record divergence. Remove each genesis chain walk and the view publication from the cutover.
      Verify: T1 passes with a copy in flight at the cutover and no divergence recorded.
- [ ] 2.7 Refuse a request for the pending collection with `COLLECTION_STORE_BUSY`, `COLLECTION_STORE_PUBLICATION_HELD` or the failed cutover's code, each with its own text. Refuse a second create with `COLLECTION_STORE_BUSY` before it writes.
      Verify: T1, `test_a_second_create_waits_for_the_first` and the updated test of 3.5 pass.
- [ ] 2.8 Make `ownership._canonical` with a `check` remove a pending create's participants, as the path without a `check` does.
      Verify: T1's title lookup of an existing collection answers.
- [ ] 2.9 Let `_routed_store` pass a served routine create whose intent is `pending` or `marker_admitted`. Refuse after `takeover.decide` when the action is not `admit`.
      Verify: T2 and T6 pass.
- [ ] 2.10 Record in `PublicationResult` whether an attempt stopped at its time limit or was cancelled. In `_settle`, admit a same-instance re-admission (action `admit`) on that result only, as a held one is. Confirm the lease first, keep the import-original refusal, and mark the publisher due.
      Verify: T2 and T4 pass.
- [ ] 2.11 Let an adopter or a restore accept a replica that carries a routine create's intent when the marker is the intent's expected marker, and finish the create.
      Verify: T6 passes.
- [ ] 2.12 Carry the stopgap's empty-stage retirement and its refusal before a create writes, if they have not merged.
      Verify: T3 and the stopgap's own tests pass.

## 3. Prove the change

- [ ] 3.1 T1: in a service test, hold the outside copy's fill. Commit an append to an existing collection and a page save, and answer a title lookup in an existing collection. Refuse a request for the new collection, and find no view file of it. Release the fill. Commit another write and hold the next copy, so that it is in flight at the cutover. The marker then names the new collection, no divergence is recorded, and a spy on the marker replacement sees the create's transaction in the installed replica.
      Verify: `test_a_routine_create_holds_only_its_own_collection` passes.
- [ ] 3.2 T2: restart the service while a routine create is pending and its copy is slow. The re-admission's copy reaches its time limit, and the tenure is admitted. A write to another collection commits before the copy finishes, and the store thread then finishes the create.
      Verify: `test_a_restart_with_a_pending_create_readmits_and_finishes` passes.
- [ ] 3.3 T3: stop the outside copy part way through its fill several times: once by an orderly waiter, once by a service stop and once during the private verification copy. No workspace entry that holds publication remains.
      Verify: `test_repeated_stopped_copies_leave_no_kept_workspace` passes.
- [ ] 3.4 T4: an adoption whose copy does not finish, and a same-instance re-admission whose copy fails with an injected file system error, each refuse with `COLLECTION_STORE_FLUSH_PENDING`.
      Verify: `test_a_copy_failure_other_than_time_still_waits` passes.
- [ ] 3.5 Change `test_a_served_create_that_misses_its_publication_deadline_recovers_without_an_owner_step` to the new contract. The append targets an existing collection and commits while the create is pending, and a request for the new collection refuses with `COLLECTION_STORE_BUSY`. The stop hands off, because its flush publishes a replica that carries the create, and the next service finishes the create. A changed marker refuses the new collection with `COLLECTION_STORE_MARKER_CONFLICT` while other writes commit.
      Verify: the test passes.
- [ ] 3.6 T5: resend a pending create while its copy is held. The replay answers `pending` without a publication attempt, and an append to another collection commits meanwhile. A resend after a covering publication cuts over.
      Verify: `test_a_resent_create_does_not_hold_the_vault` passes.
- [ ] 3.7 T6: adopt a replica that carries a routine create's intent with the marker at the intent's expected marker. The adopter finishes the create. With an unrelated marker it refuses with `COLLECTION_STORE_SYNC_PENDING`.
      Verify: `test_an_adopter_finishes_a_routine_create` passes.
- [ ] 3.8 T7: while the publisher's copy holds the oldest snapshot and the write-ahead log passes its limit, new reads take snapshots without a refusal, and no truncating checkpoint runs.
      Verify: `test_a_long_copy_does_not_close_the_reader_gate` passes.
- [ ] 3.9 Add a user note.
      Verify: the `User note decision` check passes.

## 4. Remove the stopgap's growing wait and deadline

- [ ] 4.1 After this change ships, remove from the routine create path the stopgap's doubling retry wait and its growing deadline under the vault boundary (`publication_seconds` up to its cap). The request's attempt keeps the bound of 2.4. Keep a capped back-off only for a non-routine create. Keep the stopgap's empty-stage retirement and its refusal before a create writes.
      Verify: no routine-create path holds the vault boundary longer, or waits longer, after a failure. The tests of section 3 pass.

## 5. Measure on a production-sized store

- [ ] 5.1 With the released package, on a disposable store of production size and under host load, run a routine create. Measure the request's whole hold and the cutover's hold under the vault boundary, each split into its parts. Also measure the outside copy's time, the write-ahead log's growth and read latency during it, and the stop flush's hold. Keep the numbers in private evidence.
      Verify: other writes commit during the copy, both holds stay below the mutation timeout, and the copy finishes well within the ceiling. The public record states only this outcome.
- [ ] 5.2 Set the request attempt's deadline from 5.1, and change the ceiling if the copy did not finish well within it.
      Verify: the values and their basis are in the code comments.

## 6. Record the deferred work

- [ ] 6.1 Open a follow-up for the release, stop and export flushes: copy outside the boundary first, then hold the boundary only to swap when the head has not moved. Attach the stop flush's measurement from 5.1 as private evidence.
      Verify: the follow-up exists and names this change.
- [ ] 6.2 Open a follow-up to route the served import's finish through the coverage check and cutover of this change. Include its own crash analysis for the late held files.
      Verify: the follow-up exists and names this change.
