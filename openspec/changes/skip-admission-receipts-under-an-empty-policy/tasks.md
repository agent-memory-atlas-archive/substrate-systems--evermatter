## 1. Check the premises

- [ ] 1.1 Confirm which recorders in D2 pass a hash (`_stored_admission_many(record_outcomes=True)` and `annotate_projected_hits`) and that the others pass none. Confirm that `_annotate_page` and `release_level_for` return before they record for a path outside a collection layer under an empty policy, so this change saves no row there.
- [ ] 1.2 Confirm that no caller depends on a full-release row for an ordinary path under an empty policy.
- [ ] 1.3 Confirm that `emit_boundary_receipt` appends no receipt for an unrestricted caller whose request recorded no outcome, and that it reads the collector and the request's caller, not a decided principal.
- [ ] 1.4 Confirm that each request named in the Proof list reaches its recorder in the test vault. Report any recorder that no test request reaches, and do not claim it.

## 2. The rule in `governance/egress.py`

- [ ] 2.1 Add `_receipt_ordinary_path(vault_root, rel_path)`: not RAW-marked, not in a payload tree, not `ownership.relevant`, and no bound writer. Make `_page_local_path` call it for its four shared tests and keep its own Markdown and withheld-page tests. This refactor changes no behaviour: `_page_local_path` returns what it returns today for every input.
- [ ] 2.2 Add `_receipt_row_skipped(vault_root, rel_path, *, decision, policy, outcome, principal)`. It is true when `outcome == "released"`, `decision is not None`, `decision.level == DISCLOSURE_MAX`, `policy.empty`, `_receipt_ordinary_path` and the decided principal is unrestricted hold, tested in that order. Unrestricted means `principal is not None and not caller_restricted(vault_root, principal=principal)`. Never call `current_principal()`, and treat `None` as restricted. The principal test goes last because it is not a constant-time test (D1, D1a). Otherwise it is true when today's whole-vault skip holds, which it tests second and changes in no way.
- [ ] 2.3 Add a `principal: RequestPrincipal | None = None` parameter to `_outcome_for_decision`, and pass the decided principal from each of its 21 call sites. Return early, before `_claim_path_outcome`, when the helper is true. Add no flag.
- [ ] 2.3a Add `restricted_by_principal: dict[RequestPrincipal, bool]` to `DisclosureCollector` and answer the restriction test from it, once per principal. Catch `Exception` and `request_budget.ReadBudgetExhausted` around the test, treat either as "not skipped" and do not memoize it. Receipt recording never raises.
- [ ] 2.4 In `_stored_admission_many`, add `not _receipt_row_skipped(..., principal=who)` to the `record_outcomes` condition, before `page_admission.evidence`.
- [ ] 2.5 Check that `_decide_through_store` and every verdict decision have no diff, and that `_page_local_path` differs from `HEAD` only by the refactor in task 2.1. Check that a withheld row and a `None` decision still record.

## 3. Test module

- [ ] 3.1 Create `tests/test_empty_policy_admission_receipts.py` on a temporary store-mode vault with an enrolled collection store and an empty `_Governance`.
- [ ] 3.2 Compare each request with the rule against the same request with `_receipt_row_skipped` patched to always return False. Clear every cache between the two runs. Do not patch `_receipt_ordinary_path`: `_page_local_path` also calls it, and patching it would disable verdict publication. Assert the same admitted set and the same verdict for every served unit.
- [ ] 3.3 Assert that a cold and a warm request write no row for an ordinary Markdown path or an ordinary binary, including a served ordinary page. Use one counter in both runs. It wraps `vault_store.read.owned_bytes` and `Path.read_bytes`, the two reads of `_receipt_bytes`, and records the path and length of each read. Run each request in the Proof list. For a recorder that passes no hash, assert that no row is recorded and that the cold baseline's count for each ordinary path exceeds the new run's by that path's size. For a recorder that passes a hash (`annotate_projected_hits`, Route 3), assert only that the row is absent. Do not check the calling frame of `_held_fast_evidence`: `content_permits` calls it for every candidate.
- [ ] 3.4 Assert that a collection-layer page, a RAW-marked page and a payload-tree page record their rows as today, in a vault whose store routes a path.
- [ ] 3.5 Assert that a bound-writer request still records, and that a `None` decision still records its withheld row. Produce the `None` with a tombstoned ordinary path.
- [ ] 3.6 Assert that a withheld row for an ordinary path, from a connector ceiling, still records under an empty policy. Assert that a principal under a connector ceiling keeps every full-release row too.
- [ ] 3.7 Assert that adding the first policy file makes ordinary paths record full-release rows again at the next request.
- [ ] 3.8 Assert that a request whose only outcomes were skipped rows appends no receipt for an unrestricted caller, so a failing receipt store does not refuse it.
- [ ] 3.9 Build an owner's context request with a provider audience, as `context_fit.py` does. Assert that every row the baseline records for the provider's audience on an ordinary path is present with the rule, that the owner's own rows for those paths are absent, and that the boundary receipt is still appended with the provider's rows. Check containment of the baseline's rows, not equality: the provider's row may appear where dedup hid it.
- [ ] 3.10 Make `caller_restricted` raise `OSError`, then `request_budget.ReadBudgetExhausted`, and assert that the row records and nothing escapes. Assert that a `None` principal keeps its row, and that a request deciding many ordinary paths calls `caller_restricted` once per principal.

## 4. Delivery

- [ ] 4.1 Run `tests/test_empty_policy_admission_receipts.py` and the existing receipt, guard, packet and release-walk tests. Compare failure names with a baseline from `origin/main`.
- [ ] 4.2 Add a user note only if a person would notice the change. Otherwise put `User note: none` in the PR body.
- [ ] 4.3 State in the PR the receipt delta: fewer full-release rows for an unrestricted principal under an empty policy, no receipt-store refusal for a request that recorded nothing else, and unchanged restricted-principal (provider included), withheld, collection, RAW, payload and bound-writer rows.
- [ ] 4.4 After merge, archive this change with `openspec archive` and run the strict gate before and after.
