## Why

An owner whose vault has no policy still pays a per-page cost on every request. The owner's request carries an empty policy, and an empty policy names no reason to publish a verdict. So every activation and every recall re-decides each candidate page, reads its bytes to hash it for a receipt row, and rebuilds each page's projection from scratch. None of that work can change the answer: under an empty policy an ordinary page is released in full, whatever the request. The cost grows with the number of candidate pages and repeats on every activation, so a larger vault makes every activation slower.

Two defects together cause this:

- The release-admission identity refuses an empty policy. No verdict can be published or reused for such an owner, although the identity could name every input that decides a page-local verdict.
- The receipt path hashes the page for each live decision unless the whole vault is provably empty of store-owned paths. A vault with a collection store fails that test, so every ordinary page is read and hashed again. The resulting "released" rows have no policy behind them. They contradict the rule that ungoverned recall writes no receipt.

## What Changes

1. The release-admission identity stops refusing an empty policy. It still refuses a bound writer, a blocked policy, an unresolved caller and any authorization session. Under an empty policy it also names the collection layer roots, so a layer change retires every kept verdict.
2. The held-unit read stops refusing an empty policy. Its page-local test for units stays as it is.
3. The release-walk filter keeps the page's admission when a tombstone set or a collection owner wraps it. The wrapper becomes a predicate that carries the admission and keeps its fast path. It is not a whole-release caller predicate, so the page-cut routes stay off.
4. The held fast-evidence path refuses any path that a collection layer owns. A held report row for such a path never reaches the store's projection decision with empty content.
5. The context projection of a full-access source keeps its derived parts across requests, in a bounded cache. The cache holds the current-state units, the methods, the skill block and the switched-off flag. It never holds page text. The cache key names every input that those parts read. The admission leg of the projection still runs live before each lookup.
6. These parts do not change: the collection store's own decision path, the writer's admission memo, the store's kept cache for collection pages and the final guard.

The pages that need the live decision stay live: collection-layer pages, RAW-marked pages, payload-tree pages, units that name another page or a prose name, projections with a supersedes relation, every request under a bound writer or a session, every refusal, and the final guard with its receipts.

A steady-state activation of an owner under an empty policy stops writing admission-only "released" receipt rows for ordinary pages. This follows the existing rule that ungoverned recall produces no receipt.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `release-gate`: adds the requirement that an owner under an empty policy reuses proven page-local verdicts and projections across requests, while every page and caller that needs a live decision keeps it. This capability owns the empty-policy fast path and the release decision that publishes and reuses verdicts.
- `disclosure-evidence`: adds the requirement that an owner under an empty policy writes no admission-only receipt row for an ordinary page. This capability owns the rule that ungoverned L6 recall produces no receipt.

## Impact

- Code: the release-admission identity, the held-unit read, the release-walk filter and the held fast-evidence path in `src/evermatter/governance/egress.py`. The published-admission predicate in `src/evermatter/published_admission.py`. The full-access branch of `project_source` in `src/evermatter/context_task.py`. A shared page-local unit helper that the remember path and the projection cache both call.
- Tests: one new differential module, `tests/test_empty_policy_kept_admission.py`.
- Stored data: none. No schema, derived table or receipt format changes.
- Behaviour: no page changes its release level. The only visible difference is fewer admission-only receipt rows for an owner under an empty policy, and held reports that go cold once after the change.
- Rollback: each step reverts alone and leaves no stored state behind.
