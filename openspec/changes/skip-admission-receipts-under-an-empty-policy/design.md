## Context

Checked against the worktree code of this branch. Paths are under `src/evermatter/`.

Terms, each with one meaning:

- **Empty policy:** the policy object with no rules and no scopes. Its fingerprint is `missing` and it is never blocked (`policy.empty`).
- **Page-local ordinary path:** a path that `_page_local_path` in `governance/egress.py` accepts. It is not in a collection layer, not RAW-marked, not in a payload tree, and not read under a bound writer. It is also a Markdown path.
- **Admission-only outcome:** a receipt outcome that records a page's admission to a candidate set. It does not record a page that the final guard serves.

Today `_outcome_for_decision` skips a decision only when `_file_policy_empty(vault_root, policy)` is true for the whole vault. That test is false once the collection store routes any path. Every live decision then reaches `_held_fast_evidence` or `_receipt_bytes` and reads and hashes the page. The class route does not read bytes, but it still builds and appends a row for each path.

## Goals / Non-Goals

**Goals:**

- Under an empty policy, a page-local ordinary path writes no admission-only row and reads no page bytes for one.
- The result is the same on a cold request and on a warm request.
- The admitted set, every served unit's verdict and the final guard's receipts stay as they are.

**Non-Goals:**

- No change to any verdict, release level or collection-store decision.
- No published or kept verdict for an owner (see the rejected alternatives).
- No new stored state.

## Decisions

### D1. One per-path test decides, and the recorders ask it

Add one helper in `governance/egress.py`, `_admission_row_skipped(vault_root, rel_path, policy)`. It returns `policy.empty and _page_local_path(vault_root, rel_path, withheld=False)`. It reads the path and the process state alone: no cache, no store revision and no page bytes. `withheld=False` keeps the helper from opening the page.

The rule applies to the outcome whatever its value, "released" or "withheld". This matches the existing whole-vault skip, which has no caller test either. A bound writer is the one case where that skip looks at the caller, and `_page_local_path` already excludes a bound writer.

### D2. The exact decision point of each recorder

Three routes write admission-only rows today. Each names its decision point.

- **Route 1: `_outcome_for_decision`.** Today the only skip is `decision is not None and _file_policy_empty(vault_root, policy) and not raw_protection.marked(rel_path)`. Add a keyword-only parameter `admission_only: bool = False`. When it is true and `_admission_row_skipped` is true, the function returns before `_claim_path_outcome`. The whole-vault test stays for every caller. A caller that records a served unit passes nothing, so it records as today.
- **Route 2: the `_verdict` to `_receipt_bytes` route.** `_verdict` in `release_walk_filter` calls `_outcome_for_decision` without a hash. That call then falls through to `_held_fast_evidence` and `_receipt_bytes`. `_verdict` passes `admission_only=True`. The return in Route 1 comes before the hash branch, so neither `_held_fast_evidence` nor `_receipt_bytes` runs for the path.
- **Route 3: the class route to `evidence` route.** In `_stored_admission_many(record_outcomes=True)`, the branch `if record_outcomes and not tombstoned and decision is not None and recording` calls `page_admission.evidence`, then `_resolve_l4_bridge`, then `_outcome_for_decision`. Add `not _admission_row_skipped(root, path, policy)` to that condition. The path then skips the evidence lookup and the bridge resolution too. The call that remains passes `admission_only=True`.

`judge_many` in `release_walk_filter` is the only caller of `_stored_admission_many` with `record_outcomes=True`.

Routes 1 and 2 share one decision function, so the change reads in one place for them. Route 3 tests earlier because it also avoids work before the call.

### D3. What stays as it is

- **The final guard.** Its callers do not pass `admission_only`, so they record as today.
- **A collection-layer path, a RAW-marked path, a payload-tree path, a path under a bound writer and a non-Markdown path.** `_page_local_path` refuses each, so each records exactly as today.
- **Every decision.** The helper changes no verdict, only whether a row is written.

### Rejected alternatives

- **Keep the rows and take the hashes from stored evidence, with no byte read.** It keeps rows that the spec says ungoverned recall must not produce.
- **Give the empty policy a release identity so that verdicts are published across requests.** Deferred. After this rule lands, measure the remaining cost before this is reconsidered. The earlier version of this change set the identity, a kept-projection cache and a held-read change. Its decision to route every admission consumer through the receipt-writing judge would have changed outcomes.

### Debt, not fixed here

The class route publishes from stored `simple` facts, derived at commit time. Moving a page into or out of a collection layer does not invalidate those facts, under any policy. This change does not read or rely on that cache for its decision, because `_admission_row_skipped` reads the path alone. The debt remains for the class route's verdicts.

`_PermitsFilter._permits` in `governance/egress.py` also records an outcome per candidate, with no hash, through `_receipt_bytes`. It is not an admission recorder of the three above and this change leaves it as it is. A measurement after this change decides whether it needs the same rule.

## Risks / Trade-offs

- **Receipt delta.** A reader that counted admission-only rows for an owner under an empty policy sees fewer rows. This follows the existing requirement. The final guard's receipts do not change, and the test asserts that.
- **A path that becomes collection-owned with no byte change.** `ownership.relevant` reads the path alone, so the next request records it again with no cache to retire.
- **The first policy file.** `policy.empty` becomes false, so the next request records every path as before. No state carries over.
- **Scale and performance.** The change removes a per-candidate append and a per-candidate read. `_page_local_path` with `withheld=False` does a few string and state checks for each path. It adds no query, no unbounded structure and no cache.

## Proof

The new module `tests/test_empty_policy_admission_receipts.py` runs on a temporary store-mode vault with an enrolled collection store and an empty `_Governance`.

The old behaviour is the baseline. The test patches `_admission_row_skipped` to return False for the baseline run. That is the simplest honest switch, because the patched helper is the whole difference between old and new. Each request runs once with the rule and once with the patch, and the test compares the two.

Cases:

1. The admitted set and every served unit's verdict for the owner are equal with and without the rule.
2. A cold request, with every cache cleared, writes no admission-only row for an ordinary path, and `_receipt_bytes` is not called for it. A warm repeat does the same.
3. A collection-layer page, a RAW-marked page and a payload-tree page write their rows as today.
4. Adding the first policy file makes ordinary paths record rows again at the next request.
5. The final guard's receipts are equal with and without the rule.

The high-level check is the equality of case 1 and 5 together with the absence of rows in case 2. No model judgement is involved, so no real-model run applies.

## Rollback

One revert of the three edits restores the earlier behaviour. No stored data changes.
