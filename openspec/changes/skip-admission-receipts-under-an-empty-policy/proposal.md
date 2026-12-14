## Why

An owner whose vault has no policy re-reads and re-hashes every candidate page on every activation. The only purpose of that work is to write a "released" receipt row for each page. The `disclosure-evidence` capability already says that ungoverned recall produces no receipt, so those rows contradict the spec.

The receipt recorder skips a decision only when the whole vault is provably policy-empty. That test is false as soon as a collection store routes any path. A vault with an enrolled collection store therefore pays the read and the hash for every ordinary page, although no rule can withhold any of them.

## What Changes

1. When the vault's policy is empty, an admission-only outcome for a page-local ordinary path writes no disclosure receipt row. The request does not read the page bytes for one. This holds on every request, warm or cold.
2. Every other path records exactly as today: a collection-layer path, a RAW-marked path, a payload-tree path, a path under a bound writer, and a non-Markdown path.
3. The final guard's receipts do not change. They record the units that a request serves.

The decision is per path. It does not read a cache, so a receipt never depends on cache warmth.

The change touches the three admission recorders that write admission-only rows. No release level, no verdict and no admitted set changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `disclosure-evidence`: adds the requirement that a page-local ordinary path writes no admission-only receipt row under an empty policy. This capability owns the rule that ungoverned recall produces no receipt.

## Impact

- Code: `_outcome_for_decision`, the verdict recorder in `release_walk_filter`, and `_stored_admission_many` in `src/evermatter/governance/egress.py`.
- Tests: one new module, `tests/test_empty_policy_admission_receipts.py`.
- Stored data: none. No schema, derived table or receipt format changes.
- Behaviour: no page changes its release level. An owner under an empty policy sees fewer admission-only receipt rows.
- Rollback: one revert restores the earlier behaviour and leaves no stored state behind.
