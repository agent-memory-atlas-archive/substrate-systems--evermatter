## 1. Check the premises

- [ ] 1.1 Confirm that `release_walk_filter._verdict`, and `_stored_admission_many` with `record_outcomes=True`, are the only admission recorders that write admission-only rows. Record `_PermitsFilter._permits` as left as it is.

## 2. The rule in `governance/egress.py`

- [ ] 2.1 Add `_admission_row_skipped(vault_root, rel_path, policy)`. It returns `policy.empty and _page_local_path(vault_root, rel_path, withheld=False)`.
- [ ] 2.2 Add a keyword-only `admission_only: bool = False` to `_outcome_for_decision`. When it is true and the helper is true, return before `_claim_path_outcome`. Keep the whole-vault test for every caller.
- [ ] 2.3 Pass `admission_only=True` from `_verdict` in `release_walk_filter`, so `_held_fast_evidence` and `_receipt_bytes` do not run for the path.
- [ ] 2.4 In `_stored_admission_many`, add `not _admission_row_skipped(root, path, policy)` to the `record_outcomes` condition, before `page_admission.evidence`. Pass `admission_only=True` in the call that remains.
- [ ] 2.5 Check that no served-unit caller of `_outcome_for_decision` passes `admission_only`, and that `_decide_through_store` and the final guard have no diff.

## 3. Test module

- [ ] 3.1 Create `tests/test_empty_policy_admission_receipts.py` on a temporary store-mode vault with an enrolled collection store and an empty `_Governance`.
- [ ] 3.2 Compare each request with the rule against the same request with `_admission_row_skipped` patched to return False. Assert the same admitted set and the same verdict for every served unit.
- [ ] 3.3 Assert that a cold request and a warm request each write no admission-only row for an ordinary path, and that `_receipt_bytes` is not called for it.
- [ ] 3.4 Assert that a collection-layer page, a RAW-marked page and a payload-tree page write their rows as today.
- [ ] 3.5 Assert that adding the first policy file makes ordinary paths record rows again at the next request.
- [ ] 3.6 Assert that the final guard's receipts are equal with and without the rule.

## 4. Delivery

- [ ] 4.1 Run `tests/test_empty_policy_admission_receipts.py` and the existing receipt and release-walk tests. Compare failure names with a baseline from `origin/main`.
- [ ] 4.2 Add a user note only if a person would notice the change. Otherwise put `User note: none` in the PR body.
- [ ] 4.3 State in the PR the receipt delta: fewer admission-only rows for an owner under an empty policy.
- [ ] 4.4 After merge, archive this change with `openspec archive` and run the strict gate before and after.
