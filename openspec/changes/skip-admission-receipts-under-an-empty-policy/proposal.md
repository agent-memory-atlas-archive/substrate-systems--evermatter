## Why

An owner whose vault has no policy re-reads and re-hashes every candidate page on every activation. The only purpose of that work is to write a "released" receipt row for each page. The `disclosure-evidence` capability already says that ungoverned recall produces no receipt, so those rows contradict the spec.

The receipt recorder already skips a live decision when the whole vault is provably policy-empty. That test is false as soon as a collection store routes any path. A vault with an enrolled collection store then reads and hashes every ordinary page, and every ordinary binary in full, although no rule can withhold any of them.

## What Changes

1. The existing whole-vault skip in `_outcome_for_decision` gains a per-path skip for a full release. When the policy is empty, the outcome is `released` at the full disclosure level, the path is receipt-ordinary and the caller is unrestricted, the function writes no row and reads no bytes for it. "Unrestricted" is the answer of `caller_restricted` in `governance/egress.py`: nothing, RAW included, can be withheld from the caller. A restricted caller, such as one under a connector ceiling, keeps every row. The skip holds on every request, warm or cold.
2. A receipt-ordinary path is one that no per-path rule treats specially: not RAW-marked, not in a payload tree, not in a collection layer, and not read under a bound writer. It may be any file type.
3. A withheld row still records, and so does a decision that is `None` (an unavailable read). A refusal and an unknown stay visible.
4. A path that is not receipt-ordinary records exactly as today: a collection-layer path, a RAW-marked path, a payload-tree path and a path under a bound writer.

The decision is per path. It does not read a cache, so a receipt never depends on cache warmth.

The effect: in a vault whose collection store routes at least one path, under an empty policy, an ordinary path that an unrestricted caller receives in full records no admission or guard row. A vault whose store routes no path already behaves so: the whole-vault skip drops those rows today, withheld rows included, and this change leaves that skip as it is. No release level, no verdict and no admitted set changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `disclosure-evidence`: adds the requirement that a receipt-ordinary path writes no receipt row under an empty policy. This capability owns the rule that ungoverned recall produces no receipt.

## Impact

- Code: `_outcome_for_decision`, the early condition in `_stored_admission_many`, and two new helpers (a path predicate and the skip test) in `src/evermatter/governance/egress.py`. `_page_local_path` calls the new predicate for its four shared tests and changes no behaviour.
- Tests: one new module, `tests/test_empty_policy_admission_receipts.py`.
- Stored data: none. No schema, derived table or receipt format changes.
- Behaviour: no page changes its release level. An unrestricted caller under an empty policy sees fewer receipt rows. A restricted caller's rows, withheld rows and collection-layer, RAW-marked, payload-tree and bound-writer rows are unchanged.
- Receipt-store failure: an unrestricted caller's boundary appends a receipt only when the request recorded an outcome or the caller is restricted (`emit_boundary_receipt`). A request whose only outcomes were skipped rows now appends none. In a vault whose store routes a path, a receipt-store failure therefore no longer refuses those ordinary full-release reads. A vault with no collection store has this property today.
- Rollback: one revert restores the earlier behaviour and leaves no stored state behind.
