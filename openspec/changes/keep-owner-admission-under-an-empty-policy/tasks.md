## 1. Check the premises

- [ ] 1.1 Confirm that `decide()` with an empty scope set under an empty policy returns full release for the owner and for a restricted caller. Record the result in the PR.

## 2. Decisions in `governance/egress.py`

- [ ] 2.1 D1: stop `_release_admission_identity` refusing `policy.empty`. Keep refusing a bound writer, a blocked policy, an unresolved caller and any authorization session. Add `collection_store.ownership._layer_roots()` to the tuple when the policy is empty.
- [ ] 2.2 D2: drop the `policy.empty` early return in `_HeldRead.open`. Leave the page-local unit test of the remember path as it is.
- [ ] 2.3 D3: make the `owned` branch of `release_walk_filter` return a subclass of `AdmittedPredicate`. Its `__call__` is the existing fast lambda and its `.admission` is `keep`'s admission. It is not a `CallerRelease`.
- [ ] 2.4 D4: make `_held_fast_evidence` return None for any path with `ownership.relevant(rel_path)` true. Check that a held row for a collection path takes the full-proof path.

## 3. Shared page-local unit helper and the projection cache

- [ ] 3.1 Factor the page-local unit test of the remember path into one helper. Call it from the remember path and from the projection cache. Leave the remember path's behaviour unchanged.
- [ ] 3.2 D5: add a bounded LRU in the full-access branch of `project_source` in `context_task.py`. It holds `(current, methods, skill, switched_off)` and never page text.
- [ ] 3.3 Build the key from the vault root, the source ref, `page.snapshot_hash`, the frozen identity of D1, the caller's purpose, the caller's restricted bit, the roles hash, the status-registry snapshot hash, the hash of `selected.definitions` and `date.today()`.
- [ ] 3.4 Keep an entry only when `_page_local_path` passes, no unit has a `supersedes` relation, every method unit passes the helper of 3.1 and `methods` is not None.
- [ ] 3.5 Run `_admission_leg` live before every lookup.
- [ ] 3.6 D6: check that `_decide_through_store`, the `admission_memo` writer route, `projection_decision`'s kept cache and the final guard have no diff.

## 4. Differential test module

- [ ] 4.1 Create `tests/test_empty_policy_kept_admission.py` on a temporary store-mode vault with an enrolled collection store and an empty `_Governance`. Run each case warm, then cold with every cache cleared. Assert the same admitted set, unit verdicts, projection and guard receipts.
- [ ] 4.2 Case: an ordinary edit, then the owner's next request (read-your-writes).
- [ ] 4.3 Case: a tombstone added, then removed.
- [ ] 4.4 Case: a RAW mark added.
- [ ] 4.5 Case: a page moved into a collection layer.
- [ ] 4.6 Case: a Knowledge Base root rename.
- [ ] 4.7 Case: a stale collection render (live 0).
- [ ] 4.8 Case: an unreadable page.
- [ ] 4.9 Case: the first policy file added.
- [ ] 4.10 Case: a connector ceiling or a read view changed.
- [ ] 4.11 Case: a purpose changed.
- [ ] 4.12 Case: a restricted caller.
- [ ] 4.13 Case: a bound-writer request.
- [ ] 4.14 Case: a unit that links a collection page.
- [ ] 4.15 Case: a page with a `supersedes` relation.
- [ ] 4.16 Case: a roles change.
- [ ] 4.17 Case: a status-registry change.
- [ ] 4.18 Case: a date rollover.
- [ ] 4.19 Case: an LRU eviction.
- [ ] 4.20 Assertion: a warm repeat decides no ordinary page live (the `_live` span counts 0).
- [ ] 4.21 Assertion: `_receipt_bytes` is not called for the carry candidates of a warm repeat.

## 5. Delivery

- [ ] 5.1 Run `tests/test_empty_policy_kept_admission.py` and the existing tests of the changed modules. Compare failure names with a baseline from `origin/main`.
- [ ] 5.2 Add a user note only if a person would notice the change. Otherwise put `User note: none` in the PR body.
- [ ] 5.3 State in the PR the receipt delta of D1: fewer admission-only "released" rows for an owner under an empty policy.
- [ ] 5.4 After merge, archive this change with `openspec archive` and run the strict gate before and after.
