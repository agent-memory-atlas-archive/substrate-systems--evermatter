## 1. Check the premises

- [ ] 1.1 Confirm which recorders in D2 pass a hash (`_stored_admission_many(record_outcomes=True)` and `annotate_projected_hits`) and that the others pass none. Confirm that `_annotate_page` and `release_level_for` return before they record for a path outside a collection layer under an empty policy, so this change saves no row there.
- [ ] 1.2 Confirm that no caller depends on a full-release row for an ordinary path under an empty policy.
- [ ] 1.3 Confirm that `emit_boundary_receipt` appends no receipt for an unrestricted caller whose request recorded no outcome.

## 2. The rule in `governance/egress.py`

- [ ] 2.1 Add `_receipt_ordinary_path(vault_root, rel_path)`: not RAW-marked, not in a payload tree, not `ownership.relevant`, and no bound writer. Make `_page_local_path` call it for its four shared tests and keep its own Markdown and withheld-page tests. This refactor changes no behaviour: `_page_local_path` returns what it returns today for every input.
- [ ] 2.2 Add `_receipt_row_skipped(vault_root, rel_path, *, decision, policy, outcome)`. It is true when `outcome == "released"`, `decision is not None`, `decision.level == DISCLOSURE_MAX`, `policy.empty`, `_receipt_ordinary_path` and `not caller_restricted(vault_root)` hold, tested in that order. The caller test goes last because it is not a constant-time test (D1). Otherwise it is true when today's whole-vault skip holds, which it tests second and changes in no way.
- [ ] 2.3 Return early from `_outcome_for_decision`, before `_claim_path_outcome`, when the helper is true. Add no flag and change no caller.
- [ ] 2.4 In `_stored_admission_many`, add `not _receipt_row_skipped(...)` to the `record_outcomes` condition, before `page_admission.evidence`.
- [ ] 2.5 Check that `_decide_through_store` and every verdict decision have no diff, and that `_page_local_path` differs from `HEAD` only by the refactor in task 2.1. Check that a withheld row and a `None` decision still record.

## 3. Test module

- [ ] 3.1 Create `tests/test_empty_policy_admission_receipts.py` on a temporary store-mode vault with an enrolled collection store and an empty `_Governance`.
- [ ] 3.2 Compare each request with the rule against the same request with `_receipt_row_skipped` patched to always return False. Clear every cache between the two runs. Do not patch `_receipt_ordinary_path`: `_page_local_path` also calls it, and patching it would disable verdict publication. Assert the same admitted set and the same verdict for every served unit.
- [ ] 3.3 Assert that a cold and a warm request write no row for an ordinary Markdown path or an ordinary binary, including a served ordinary page. Count the bytes read per ordinary path over the whole request with one counter, used identically in the baseline run and the new run. Assert that the baseline's count exceeds the new run's for every ordinary path, and that the excess is the receipt's read. Do not check the calling frame of `_held_fast_evidence`: `content_permits` calls it for every candidate.
- [ ] 3.4 Assert that a collection-layer page, a RAW-marked page and a payload-tree page record their rows as today, in a vault whose store routes a path.
- [ ] 3.5 Assert that a bound-writer request still records, and that a `None` decision still records its withheld row. Produce the `None` with a tombstoned ordinary path.
- [ ] 3.6 Assert that a withheld row for an ordinary path, from a connector ceiling, still records under an empty policy. Assert that a restricted caller keeps every full-release row too.
- [ ] 3.7 Assert that adding the first policy file makes ordinary paths record full-release rows again at the next request.
- [ ] 3.8 Assert that a request whose only outcomes were skipped rows appends no receipt for an unrestricted caller, so a failing receipt store does not refuse it.

## 4. Delivery

- [ ] 4.1 Run `tests/test_empty_policy_admission_receipts.py` and the existing receipt, guard, packet and release-walk tests. Compare failure names with a baseline from `origin/main`.
- [ ] 4.2 Add a user note only if a person would notice the change. Otherwise put `User note: none` in the PR body.
- [ ] 4.3 State in the PR the receipt delta: fewer full-release rows for an unrestricted caller under an empty policy, no receipt-store refusal for a request that recorded nothing else, and unchanged restricted-caller, withheld, collection, RAW, payload and bound-writer rows.
- [ ] 4.4 After merge, archive this change with `openspec archive` and run the strict gate before and after.
