## 1. Check the premises

- [ ] 1.1 Confirm that each recorder in D2 reaches `_outcome_for_decision` without a hash, and that `_stored_admission_many(record_outcomes=True)` is the one route that passes a hash.
- [ ] 1.2 Confirm that no caller depends on a row for an ordinary path under an empty policy.

## 2. The rule in `governance/egress.py`

- [ ] 2.1 Add `_receipt_ordinary_path(vault_root, rel_path)`: not RAW-marked, not in a payload tree, not `ownership.relevant`, and no bound writer. Make `_page_local_path` call it for those tests and keep its own Markdown and withheld-page tests.
- [ ] 2.2 Add `_receipt_row_skipped(vault_root, rel_path, *, decision, policy)`. It is true when `decision is not None` and either today's whole-vault skip holds or `policy.empty` and `_receipt_ordinary_path`.
- [ ] 2.3 Return early from `_outcome_for_decision`, before `_claim_path_outcome`, when the helper is true. Add no flag and change no caller.
- [ ] 2.4 In `_stored_admission_many`, add `not _receipt_row_skipped(...)` to the `record_outcomes` condition, before `page_admission.evidence`.
- [ ] 2.5 Check that `_decide_through_store` and every verdict path have no diff, and that a `None` decision still records.

## 3. Test module

- [ ] 3.1 Create `tests/test_empty_policy_admission_receipts.py` on a temporary store-mode vault with an enrolled collection store and an empty `_Governance`.
- [ ] 3.2 Compare each request with the rule against the same request with `_receipt_ordinary_path` patched to return False. Assert the same admitted set and the same verdict for every served unit.
- [ ] 3.3 Assert that a cold and a warm request write no row for an ordinary Markdown path or an ordinary binary, including a served ordinary page, and that `_receipt_bytes` and `_held_fast_evidence` are not called for them.
- [ ] 3.4 Assert that a collection-layer page, a RAW-marked page and a payload-tree page record their rows as today.
- [ ] 3.5 Assert that a bound-writer request still records, and that a `None` decision still records its withheld row.
- [ ] 3.6 Assert that a caller under a connector ceiling writes no row for an ordinary path.
- [ ] 3.7 Assert that adding the first policy file makes ordinary paths record rows again at the next request.

## 4. Delivery

- [ ] 4.1 Run `tests/test_empty_policy_admission_receipts.py` and the existing receipt, guard, packet and release-walk tests. Compare failure names with a baseline from `origin/main`.
- [ ] 4.2 Add a user note only if a person would notice the change. Otherwise put `User note: none` in the PR body.
- [ ] 4.3 State in the PR the receipt delta: fewer receipt rows for an owner under an empty policy, and unchanged collection, RAW, payload and bound-writer rows.
- [ ] 4.4 After merge, archive this change with `openspec archive` and run the strict gate before and after.
