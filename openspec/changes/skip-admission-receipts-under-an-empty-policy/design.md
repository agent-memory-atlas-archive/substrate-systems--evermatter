## Context

Checked against the worktree code of this branch. Paths are under `src/evermatter/`.

Terms, each with one meaning:

- **Empty policy:** the policy object with no rules and no scopes. Its fingerprint is `missing` and it is never blocked (`policy.empty`).
- **Receipt-ordinary path:** a path that the per-path predicate `_receipt_ordinary_path` accepts (D1). It is not RAW-marked, not in a payload tree, not in a collection layer (`ownership.relevant`), and not read under a bound writer. Its file type does not matter.
- **Full release:** an outcome of `released` whose decision is at `DISCLOSURE_MAX`.
- **Whole-vault skip:** the test in `_outcome_for_decision` today: `decision is not None and _file_policy_empty(vault_root, policy) and not raw_protection.marked(rel_path)`. It drops withheld rows too.

`_file_policy_empty` is true only when the policy is empty and the collection store routes no path (and, under a bound writer, the caller is unrestricted). Once the store routes any path it is false for the whole vault. Every recorder that passes no hash then falls through to `_held_fast_evidence` and `_receipt_bytes`, which read and hash the page, or the whole binary. The class route does not read bytes, but it still builds and appends a row for each path.

## Goals / Non-Goals

**Goals:**

- Under an empty policy, a full release of a receipt-ordinary path writes no row and reads no bytes for one, for every caller of `_outcome_for_decision`.
- The result is the same on a cold request and on a warm request.
- The admitted set and every served unit's verdict stay as they are.
- A collection-layer, RAW-marked, payload-tree or bound-writer path, a withheld row and an unavailable read record exactly as today.

**Non-Goals:**

- No change to any verdict, release level or collection-store decision.
- No published or kept verdict for an owner (see the rejected alternatives).
- No new stored state.

## Decisions

### D1. One path predicate, and the skip lives in `_outcome_for_decision`

Add `_receipt_ordinary_path(vault_root, rel_path)` in `governance/egress.py`. It returns true when the path is not RAW-marked, not in a payload tree, not `ownership.relevant`, and `bound_writer(vault_root)` is `None`. It reads the path and the process state alone: no cache, no store revision and no page bytes.

`_page_local_path` answers a different question: whether a verdict can be published as the page's own. It also refuses non-Markdown files, because a binary is classified from its companions, and it can open a page for a withheld verdict. Those two refusals are right for publishing a verdict and wrong for a receipt. A receipt row needs no companion, and a Markdown-only rule would keep reading every ordinary binary in full. So `_page_local_path` calls `_receipt_ordinary_path` for the four shared tests and adds its Markdown and withheld-page tests. The four tests then live once.

The skip condition in `_outcome_for_decision` becomes true when either test below holds. The function tests them in this order:

1. A full release of an ordinary path: `outcome == "released"`, `decision is not None`, `decision.level == DISCLOSURE_MAX`, `policy.empty`, and `_receipt_ordinary_path(vault_root, rel_path)`, in that order, cheap tests first.
2. Today's whole-vault skip, unchanged, including its RAW clause. The function evaluates it only when test 1 is false.

The order matters for cost. The whole-vault skip calls `_file_policy_empty`, which calls `ownership.routes_no_path`. Outside an enclosing ownership read scope, that call opens a new scope and resolves ownership again on every call. Test 1 reads the path and the process state alone, so an ordinary full release returns before that resolution, on every route, Route 3 included.

The function returns before `_claim_path_outcome` when either test holds. A shared helper, `_receipt_row_skipped(vault_root, rel_path, *, decision, policy, outcome)`, holds both tests so that `_outcome_for_decision` and Route 3 below ask one thing.

Only a full release skips. A withheld row records a refusal by a content floor: a connector ceiling, a refused container parent, or a registry or pack-state refusal. `_decide_path` returns `Decision(DISCLOSURE_MIN)` for each, and none depends on the policy, so an empty policy does not make that row unneeded. The unavailable read (`decision is None`) also records, so a refusal and an unknown stay visible. An outcome other than `released` (`release_authorized`, for one) records as before.

There is no `admission_only` flag. Every caller gets the rule, because a full-release row that no rule can need is as unneeded for a guard or a packet as for an admission.

### D2. The recorders that reach it

Each recorder below calls `_outcome_for_decision` and gets the rule from D1 with no edit of its own. Two groups differ by whether the call passes a content hash.

No hash. The call falls through to `_held_fast_evidence` and `_receipt_bytes` today:

- `annotate_hits`, in its `releasable` recorder, records released and withheld outcomes per hit.
- `guard_graph_context` and `guard_referents` record an outcome per candidate path.
- `_PacketRelease.decide` records when `record == "all"`, or when the outcome is withheld.
- `filter_withheld_entries`, in its `_permitted` recorder, records an outcome per vault item it names.
- `_ArtifactReferenceGate._permits` records an outcome per referenced path when no release function is set.
- `release_walk_filter`, in `_verdict`, records an outcome for each walked path.
- `annotate_dataset` records an outcome per dataset path.
- `release_level_for` records unless the caller asks for `record=False`. It passes a hash only for an artifact copy.
- `_release_level_for_path_only_snapshot` records for a canonical decision and for a computed one, when the caller names a `receipt_decision`.
- `_unplaced` always passes `decision=None`, so it records as today.

A hash. The call reads no bytes in `_outcome_for_decision`, and it still appends a row today, so the rule drops that row:

- `annotate_projected_hits` passes the hit's snapshot hash for a released and for a withheld outcome.
- `_annotate_page` passes the snapshot hash and size for a released and for a withheld outcome.
- `release_level_for`, when it holds an artifact copy.
- `_stored_admission_many(record_outcomes=True)`, called Route 3 below.

Route 3 is the one call that also does work before the call. `_stored_admission_many(record_outcomes=True)` reads `page_admission.evidence` and resolves the L4 bridge before it calls `_outcome_for_decision`. Its early condition `record_outcomes and not tombstoned and decision is not None and recording` gains `not _receipt_row_skipped(root, path, decision=decision, policy=policy, outcome=...)`, with `outcome` as `"released" if allowed else "withheld"`, as the call passes it. That saves the evidence lookup and the bridge resolution for a row that D1 would drop anyway. The early check uses the decision before bridge resolution. The resolution changes a decision only at level L4, so a full-release decision is the same before and after. The early check is a saving only: without it the call still returns at D1 with the same result.

`release_level_for` already skips per path, and the new predicate must not replace it. Under an empty policy it returns `DISCLOSURE_MAX` before it records when `_file_policy_empty(..., rel_path=...)` is true. That test is `policy.empty and ownership.owned(vault_root, rel_path) is None`. The new predicate uses `ownership.relevant` instead:

- `ownership.relevant(path)` reads the path alone. It is true for every path in or under a profile's placement-layer folder, and for `None`. It uses no store state.
- `ownership.owned(root, path)` returns `None` at once when `relevant` is false. Otherwise it resolves the collection declarations (`current(root).owner(...)`) and returns the entry that owns the path. It is `None` for a layer path that no declaration owns, and it needs a store read that can fail: its callers catch `CollectionStoreError`.

So `relevant` covers every layer path that `owned` can be `None` for: a layer file page that no declaration owns now, which can become owned with no byte change, and any layer path while that store read fails. The receipt rule needs the path-only answer so that it depends on no cache, no store state and no warmth. Merging the two would either make `release_level_for` skip rows for layer pages that the store later claims, or make the receipt rule depend on a store read. Keep them apart.

### D3. What stays as it is

- **A withheld row.** It records as today, whatever the path, because the skip is for a full release only.
- **A decision of `None`.** The unavailable read is not skipped. It keeps its visible withheld row.
- **Collection-layer, RAW-marked and payload-tree paths, and a path under a bound writer.** `_receipt_ordinary_path` refuses each, so each records exactly as today.
- **Every decision.** The rule changes no verdict, only whether a full-release row is written and whether bytes are read for it.
- **A non-empty policy.** The first policy file makes `policy.empty` false, so the next request records every path as before. No state carries over.

### D4. The dedup interaction

`_claim_path_outcome` dedups on (path, outcome, level). Its claim comes after the skip, so a skipped path never claims or records the key. With the skip in `_outcome_for_decision`, which every route calls, no route claims or records the key for an ordinary path. No later route finds a claimed key and re-reads it for a different reason, and none finds an unclaimed key and records a row that an earlier route skipped. A path that is not ordinary claims and records as today, once per key.

### Rejected alternatives

- **An `admission_only` flag so that only the admission recorders skip.** It leaves every guard, packet and artifact-gate row in place, and those rows are what a store-mode owner pays for next. It also splits one rule into two.
- **Skip every outcome, as the whole-vault skip does.** It drops withheld rows, which hides a content-floor refusal.
- **Use `_page_local_path` as the predicate.** It refuses non-Markdown files, so every ordinary binary would keep being read in full.
- **Keep the rows and take the hashes from stored evidence, with no byte read.** It keeps rows that the spec says ungoverned recall must not produce.
- **Give the empty policy a release identity so that verdicts are published across requests.** Deferred. After this rule lands, measure the remaining cost before this is reconsidered. An earlier version of this change set the identity, a kept-projection cache and a held-read change, and routed every admission consumer through the receipt-writing judge, which would have changed outcomes.

### Debt, not fixed here

The class route publishes from stored `simple` facts, derived at commit time. Moving a page into or out of a collection layer does not invalidate those facts, under any policy. This change does not read or rely on that cache, because `_receipt_ordinary_path` reads the path alone. The debt remains for the class route's verdicts.

The whole-vault skip drops withheld rows as well as full releases, in a vault whose store routes no path. The change keeps that test as it is. It does not change which rows that test drops.

## Risks / Trade-offs

- **Receipt delta.** A reader that counted full-release rows for an owner under an empty policy and a collection store sees fewer. This follows the existing requirement. Withheld rows stay, which a vault without a store does not write.
- **A path that becomes collection-owned with no byte change.** `ownership.relevant` reads the path alone, so the next request records it again with no cache to retire.
- **Scale and performance.** The change removes a per-candidate append and a per-candidate read for a full release, including the full read of each ordinary binary. `_receipt_ordinary_path` does a few string and state checks for each path. It adds no query, no unbounded structure and no cache.

## Proof

The new module `tests/test_empty_policy_admission_receipts.py` runs on a temporary store-mode vault with an enrolled collection store and an empty `_Governance`.

The baseline is the old behaviour. The test patches `_receipt_row_skipped` to always return False. The test does not patch `_receipt_ordinary_path`, because `_page_local_path` also calls it, and patching it would disable verdict publication and change the verdicts that case 1 compares. The test vault has an enrolled store that routes paths, so the whole-vault skip is false there, and the patched helper gives the old behaviour exactly. Each request runs once with the rule and once with the patch, and the test compares the two.

`content_permits` calls `_held_fast_evidence` for every candidate whether or not a receipt follows, so the test cannot assert that the function is never called. It asserts two narrower facts: `_receipt_bytes` is not called for an ordinary path, and `_held_fast_evidence` is not called from `_outcome_for_decision`. The test wraps `_held_fast_evidence` and checks the name of the calling frame.

Cases:

1. The admitted set and every served unit's verdict for the owner are equal with and without the rule.
2. A cold request, with every cache cleared, writes no row for an ordinary Markdown path or an ordinary binary. `_receipt_bytes` is not called for them, and `_held_fast_evidence` is not called from `_outcome_for_decision`. A warm repeat does the same. A served ordinary page is among the paths checked.
3. A collection-layer page, a RAW-marked page and a payload-tree page record their rows as today.
4. A request under a bound writer still records.
5. A decision of `None` still records its withheld row. A tombstoned ordinary path produces it: `_decide_path` returns `None` for a tombstoned path before any policy test, and `_PacketRelease.decide` then records the withheld row.
6. A withheld row for an ordinary path still records under an empty policy, from a connector ceiling.
7. Adding the first policy file makes ordinary paths record rows again at the next request.

The high-level check is cases 1 and 2 together: equal verdicts, no rows and no byte reads. No model judgement is involved, so no real-model run applies.

## Rollback

One revert of the edits restores the earlier behaviour. No stored data changes.
