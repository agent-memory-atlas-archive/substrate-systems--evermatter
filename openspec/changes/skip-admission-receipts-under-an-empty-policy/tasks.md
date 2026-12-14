## 1. Check the premises

- [ ] 1.1 Confirm which recorders in D2 pass a hash (`_stored_admission_many(record_outcomes=True)`, `annotate_projected_hits`, `_annotate_page`, and `release_level_for` with an artifact copy) and that the others pass none.
- [ ] 1.2 Confirm that no caller depends on a full-release row for an ordinary path under an empty policy.

## 2. The rule in `governance/egress.py`

- [ ] 2.1 Add `_receipt_ordinary_path(vault_root, rel_path)`: not RAW-marked, not in a payload tree, not `ownership.relevant`, and no bound writer. Make `_page_local_path` call it for those tests and keep its own Markdown and withheld-page tests.
- [ ] 2.2 Add `_receipt_row_skipped(vault_root, rel_path, *, decision, policy, outcome)`. It is true when `outcome == "released"`, `decision is not None`, `decision.level == DISCLOSURE_MAX`, `policy.empty` and `_receipt_ordinary_path` hold, tested in that order. Otherwise it is true when today's whole-vault skip holds, which it tests second and changes in no way.
- [ ] 2.3 Return early from `_outcome_for_decision`, before `_claim_path_outcome`, when the helper is true. Add no flag and change no caller.
- [ ] 2.4 In `_stored_admission_many`, add `not _receipt_row_skipped(...)` to the `record_outcomes` condition, before `page_admission.evidence`.
- [ ] 2.5 Check that `_decide_through_store` and every verdict path have no diff, and that a withheld row and a `None` decision still record.

## 3. Test module

- [ ] 3.1 Create `tests/test_empty_policy_admission_receipts.py` on a temporary store-mode vault with an enrolled collection store and an empty `_Governance`.
- [ ] 3.2 Compare each request with the rule against the same request with `_receipt_row_skipped` patched to always return False. Do not patch `_receipt_ordinary_path`: `_page_local_path` also calls it, and patching it would disable verdict publication. Assert the same admitted set and the same verdict for every served unit.
- [ ] 3.3 Assert that a cold and a warm request write no row for an ordinary Markdown path or an ordinary binary, including a served ordinary page. Assert that `_receipt_bytes` is not called for them and that `_held_fast_evidence` is not called from `_outcome_for_decision`. Wrap `_held_fast_evidence` and check the calling frame, because `content_permits` calls it for every candidate.
- [ ] 3.4 Assert that a collection-layer page, a RAW-marked page and a payload-tree page record their rows as today.
- [ ] 3.5 Assert that a bound-writer request still records, and that a `None` decision still records its withheld row. Produce the `None` with a tombstoned ordinary path.
- [ ] 3.6 Assert that a withheld row for an ordinary path, from a connector ceiling, still records under an empty policy.
- [ ] 3.7 Assert that adding the first policy file makes ordinary paths record full-release rows again at the next request.

## 4. Delivery

- [ ] 4.1 Run `tests/test_empty_policy_admission_receipts.py` and the existing receipt, guard, packet and release-walk tests. Compare failure names with a baseline from `origin/main`.
- [ ] 4.2 Add a user note only if a person would notice the change. Otherwise put `User note: none` in the PR body.
- [ ] 4.3 State in the PR the receipt delta: fewer full-release rows for an owner under an empty policy, and unchanged withheld, collection, RAW, payload and bound-writer rows.
- [ ] 4.4 After merge, archive this change with `openspec archive` and run the strict gate before and after.
