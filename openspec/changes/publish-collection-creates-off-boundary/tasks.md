## 1. Review the change before implementation

- [ ] 1.1 Give the proposal, design and spec delta, with the code paths that they cite, to a blind critic. Fix each finding that would change a reader's decision, or answer it on evidence.
      Verify: the critic's verdict is recorded, and each blocking finding is fixed or answered.

## 2. Publish a routine create outside the vault boundary

Write each step's test first where the step changes logic that branches.

- [ ] 2.1 Replace the coalesced publisher's 30 s copy deadline with a named runaway ceiling of minutes. Add a one-line comment that gives the reason for its value. Do not grow the limit after a failure.
      Verify: `test_a_large_store_publishes_past_the_request_deadline` passes.
- [ ] 2.2 Classify a create as routine from its intent, the fence, the expected marker, the absence of a supersede and the admitted store instance. Keep the tenure admitted for a routine create in `create_new` and `_resume_locked`. Keep today's bootstrap path for every other create.
      Verify: `test_a_non_routine_create_keeps_the_bootstrap_state` and T1 pass.
- [ ] 2.3 Let the create request make one orderly attempt under the boundary with its request deadline. Then answer `pending` and mark the coalesced publisher due now.
      Verify: `test_a_create_on_a_small_store_finishes_in_its_request` and T1 pass.
- [ ] 2.4 Check coverage in `_create_tick` with indexed reads and no boundary. Cut over only when the published head covers the create. Back off only after a failed cutover or for a non-routine create.
      Verify: `test_a_replica_that_does_not_cover_the_create_leaves_the_marker` passes.
- [ ] 2.5 Make the routine cutover check the covering head, the current epoch and intent digest, and the installed replica's digest. Remove each genesis chain walk from that path.
      Verify: T1's spy on the marker replacement sees the create's transaction in the installed replica.
- [ ] 2.6 Refuse a request for the pending collection with `COLLECTION_STORE_BUSY` and a text that says its publication is finishing. Refuse a second create with `COLLECTION_STORE_BUSY` before it writes. Keep the store thread's view pass off the pending collection.
      Verify: T1 and `test_a_second_create_waits_for_the_first` pass.
- [ ] 2.7 Let `_routed_store` re-admit a same-instance tenure while a routine create is pending.
      Verify: T2 passes.
- [ ] 2.8 In `_settle`, admit a same-instance re-admission (action `admit`) whose publication is `retry_pending`, as a held one is. Confirm the lease for the token first, keep the import-original refusal, and mark the publisher due.
      Verify: T2 and T4 pass.
- [ ] 2.9 Update the texts of the served create's pending warning and of `preview.selected_writer` to say that only the new collection waits.
      Verify: T1 checks the warning and the refusal texts.

## 3. Prove the change

- [ ] 3.1 T1: in a service test, hold the outside copy's fill on an event. Commit an append to an existing collection and a page save. Refuse a request for the new collection, and find no view file of it. Release the event. The marker then names the new collection, and a spy on the marker replacement sees the create's transaction in the installed replica.
      Verify: `test_a_routine_create_holds_only_its_own_collection` passes.
- [ ] 3.2 T2: restart the service while a routine create is pending and its copy is slow. A write to another collection commits before the copy finishes, and the store thread then finishes the create.
      Verify: `test_a_restart_with_a_pending_create_readmits_and_finishes` passes.
- [ ] 3.3 T3: stop the outside copy part way through its fill several times, once by an orderly waiter and once by a stop. No workspace entry that holds publication remains.
      Verify: `test_repeated_stopped_copies_leave_no_kept_workspace` passes.
- [ ] 3.4 T4: an adoption whose copy does not finish still refuses with `COLLECTION_STORE_FLUSH_PENDING`.
      Verify: `test_an_adoption_whose_copy_does_not_finish_still_waits` passes.
- [ ] 3.5 Change `test_a_served_create_that_misses_its_publication_deadline_recovers_without_an_owner_step` to the new contract: the append commits while the create is pending.
      Verify: the test passes.
- [ ] 3.6 Add a user note.
      Verify: the `User note decision` check passes.

## 4. Remove the stopgap's growing wait

- [ ] 4.1 After this change ships, remove the stopgap's doubling retry wait for a pending create from the routine create path. Also remove any longer publication deadline that the stopgap added. Keep a capped back-off only for a failed cutover and for a non-routine create. Keep the stopgap's empty-stage retirement and its refusal before a create writes.
      Verify: no routine-create path has a wait that grows after a failure. The tests of 3.1 to 3.4 pass.

## 5. Measure the cutover on a production-sized store

- [ ] 5.1 With the released package, on a disposable store of production size and under host load, run a routine create. Measure the cutover's hold under the vault boundary and compare it with one hash of the installed replica. Also measure the request's orderly attempt, the stop flush's hold and the growth of the write-ahead log during the outside copy. Keep the numbers in private evidence.
      Verify: other writes commit during the copy, and the cutover's hold stays within one replica hash and a constant number of reads. The public record states only this outcome.

## 6. Record the deferred work

- [ ] 6.1 Open a follow-up for the release, stop and export flushes: copy outside the boundary first, then hold the boundary only to swap when the head has not moved. Attach the stop flush's measurement from 5.1 as private evidence.
      Verify: the follow-up exists and names this change.
- [ ] 6.2 Open a follow-up to route the served import's finish through the coverage check and cutover of this change. Include its own crash analysis for the late held files.
      Verify: the follow-up exists and names this change.
