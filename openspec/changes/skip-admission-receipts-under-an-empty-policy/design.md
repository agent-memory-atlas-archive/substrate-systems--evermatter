## Context

Checked against the worktree code of this branch. Paths are under `src/evermatter/`.

Terms, each with one meaning:

- **Empty policy:** the policy object with no rules and no scopes. Its fingerprint is `missing` and it is never blocked (`policy.empty`).
- **Receipt-ordinary path:** a path that the per-path predicate `_receipt_ordinary_path` accepts (D1). It is not RAW-marked, not in a payload tree, not in a collection layer (`ownership.relevant`), and not read under a bound writer. Its file type does not matter.
- **Whole-vault skip:** the test in `_outcome_for_decision` today: `decision is not None and _file_policy_empty(vault_root, policy) and not raw_protection.marked(rel_path)`.

`_file_policy_empty` is true only when the policy is empty and the collection store routes no path (and, under a bound writer, the caller is unrestricted). Once the store routes any path it is false for the whole vault. Every recorder that passes no hash then falls through to `_held_fast_evidence` and `_receipt_bytes`, which read and hash the page, or the whole binary. The class route does not read bytes, but it still builds and appends a row for each path.

## Goals / Non-Goals

**Goals:**

- Under an empty policy, a receipt-ordinary path writes no row and reads no bytes for one, for every caller of `_outcome_for_decision`.
- The result is the same on a cold request and on a warm request.
- The admitted set and every served unit's verdict stay as they are.
- A collection-layer, RAW-marked, payload-tree or bound-writer path, and an unavailable read, record exactly as today.

**Non-Goals:**

- No change to any verdict, release level or collection-store decision.
- No published or kept verdict for an owner (see the rejected alternatives).
- No new stored state.

## Decisions

### D1. One path predicate, and the skip lives in `_outcome_for_decision`

Add `_receipt_ordinary_path(vault_root, rel_path)` in `governance/egress.py`. It returns true when the path is not RAW-marked, not in a payload tree, not `ownership.relevant`, and `bound_writer(vault_root)` is `None`. It reads the path and the process state alone: no cache, no store revision and no page bytes.

`_page_local_path` answers a different question: whether a verdict can be published as the page's own. It also refuses non-Markdown files, because a binary is classified from its companions, and it can open a page for a withheld verdict. Those two refusals are right for publishing a verdict and wrong for a receipt. A receipt row needs no companion, and a Markdown-only rule would keep reading every ordinary binary in full. So `_page_local_path` calls `_receipt_ordinary_path` for the four shared tests and adds its Markdown and withheld-page tests. The four tests then live once.

The skip condition in `_outcome_for_decision` becomes:

- `decision is not None`, and
- either today's whole-vault skip holds (unchanged, including its RAW clause), or `policy.empty` and `_receipt_ordinary_path(vault_root, rel_path)`.

The function returns before `_claim_path_outcome` when it holds. A shared helper, `_receipt_row_skipped(vault_root, rel_path, *, decision, policy)`, holds the whole condition so that `_outcome_for_decision` and Route 3 below ask one thing. The rule applies to the outcome whatever its value, "released" or "withheld", as the whole-vault skip does today.

There is no `admission_only` flag. Every caller gets the rule, because a row that no rule can need is as unneeded for a guard or a packet as for an admission.

### D2. The recorders that reach it

Each of these calls `_outcome_for_decision` without a hash, and each gets the rule from D1 with no edit of its own:

- `annotate_hits` records released and withheld outcomes per hit.
- `guard_graph_context` records an outcome per candidate path.
- `guard_referents` records an outcome per candidate path.
- `_PacketRelease.decide` records when `record == "all"`, or when the outcome is withheld.
- `filter_withheld_entries`, in its `_permitted` recorder, records an outcome per vault item it names.
- `_ArtifactReferenceGate._permits` records an outcome per referenced path when no release function is set.
- `release_walk_filter`, in `_verdict`, records an outcome for each walked path.

Other callers (`annotate_projected_hits`, `_annotate_page`, `annotate_dataset`, `_unplaced`) reach the same function and get the rule too.

Route 3 is the exception that passes a hash. `_stored_admission_many(record_outcomes=True)` reads `page_admission.evidence` and resolves the L4 bridge before it calls `_outcome_for_decision`. Its early condition `record_outcomes and not tombstoned and decision is not None and recording` gains `not _receipt_row_skipped(root, path, decision=decision, policy=policy)`. That saves the evidence lookup and the bridge resolution for a row that D1 would drop anyway. It is a saving only: without it the call still returns at D1 with the same result.

### D3. What stays as it is

- **A decision of `None`.** The unavailable read is not skipped. It keeps its visible withheld row.
- **Collection-layer, RAW-marked and payload-tree paths, and a path under a bound writer.** `_receipt_ordinary_path` refuses each, so each records exactly as today.
- **Every decision.** The rule changes no verdict, only whether a row is written and whether bytes are read for it.
- **A non-empty policy.** The first policy file makes `policy.empty` false, so the next request records every path as before. No state carries over.
- **A caller under a connector ceiling.** Its rows go, as they go today for a vault without a store, because the whole-vault skip does not look at the ceiling either.

### D4. The dedup interaction

`_claim_path_outcome` dedups on (path, outcome, level). Its claim comes after the skip, so a skipped path never claims or records the key. With the skip in `_outcome_for_decision`, which every route calls, no route claims or records the key for an ordinary path. No later route finds a claimed key and re-reads it for a different reason, and none finds an unclaimed key and records a row that an earlier route skipped. A path that is not ordinary claims and records as today, once per key.

### Rejected alternatives

- **An `admission_only` flag so that only the admission recorders skip.** It leaves every guard, packet and artifact-gate row in place, and those rows are what a store-mode owner pays for next. It also splits one rule into two.
- **Use `_page_local_path` as the predicate.** It refuses non-Markdown files, so every ordinary binary would keep being read in full.
- **Keep the rows and take the hashes from stored evidence, with no byte read.** It keeps rows that the spec says ungoverned recall must not produce.
- **Give the empty policy a release identity so that verdicts are published across requests.** Deferred. After this rule lands, measure the remaining cost before this is reconsidered. An earlier version of this change set the identity, a kept-projection cache and a held-read change, and routed every admission consumer through the receipt-writing judge, which would have changed outcomes.

### Debt, not fixed here

The class route publishes from stored `simple` facts, derived at commit time. Moving a page into or out of a collection layer does not invalidate those facts, under any policy. This change does not read or rely on that cache, because `_receipt_ordinary_path` reads the path alone. The debt remains for the class route's verdicts.

## Risks / Trade-offs

- **Receipt delta.** A reader that counted receipt rows for an owner under an empty policy and a collection store sees fewer. This follows the existing requirement, and it makes such a vault match a vault without a store.
- **A path that becomes collection-owned with no byte change.** `ownership.relevant` reads the path alone, so the next request records it again with no cache to retire.
- **Scale and performance.** The change removes a per-candidate append and a per-candidate read, including the full read of each ordinary binary. `_receipt_ordinary_path` does a few string and state checks for each path. It adds no query, no unbounded structure and no cache.

## Proof

The new module `tests/test_empty_policy_admission_receipts.py` runs on a temporary store-mode vault with an enrolled collection store and an empty `_Governance`.

The baseline is the old behaviour. The test patches `_receipt_ordinary_path` to return False, which leaves the whole-vault skip as the only skip, as before. Each request runs once with the rule and once with the patch, and the test compares the two.

Cases:

1. The admitted set and every served unit's verdict for the owner are equal with and without the rule.
2. A cold request, with every cache cleared, writes no row for an ordinary Markdown path or an ordinary binary, and `_receipt_bytes` and `_held_fast_evidence` are not called for them. A warm repeat does the same. A served ordinary page is among the paths checked.
3. A collection-layer page, a RAW-marked page and a payload-tree page record their rows as today.
4. A request under a bound writer still records.
5. A decision of `None` (an unavailable read) still records its withheld row.
6. A caller under a connector ceiling records no row for an ordinary path, as for a vault without a store.
7. Adding the first policy file makes ordinary paths record rows again at the next request.

The high-level check is cases 1 and 2 together: equal verdicts, no rows and no byte reads. No model judgement is involved, so no real-model run applies.

## Rollback

One revert of the edits restores the earlier behaviour. No stored data changes.
