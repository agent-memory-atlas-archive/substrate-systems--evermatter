## Context

Checked against the code of `origin/main` at the time of writing. Paths are under `src/evermatter/`. The seven premise corrections below replace an earlier reading of the problem. Each names the code that shows it.

Terms, each with one meaning:

- **Empty policy:** the policy object with no rules and no scopes. Its fingerprint is `missing`, it is never blocked, and it holds no rule that names an owner or a purpose.
- **Kept verdict:** a release verdict that a request publishes for later requests to reuse, together with the inputs that prove it current.
- **Admission:** the predicate-side object in `published_admission.py` that lets a reader decide many pages in one batch and publish the page-local ones.
- **Page-local path:** a path whose verdict depends on the page's own bytes alone. `_page_local_path` in `governance/egress.py` decides it.
- **Owner:** the vault's own principal. Under an empty policy an ordinary page is released to the owner in full.

### Premise corrections

- **P1. Ordinary pages never reach the store.** `projection_route` in `collection_store/runtime.py` returns None for a path outside a collection layer, and `_decide_path` in `governance/egress.py` returns full release before it reads bytes. The store decides only collection pages.
- **P2. The per-page re-read and hash is receipt-driven.** `_outcome_for_decision` in `governance/egress.py` skips a decision only when the whole vault is provably policy-empty (`_file_policy_empty`). That test is false once the store routes any path, so every live decision goes on to `_receipt_bytes` and hashes the page. The cost is receipt work, not decision work.
- **P3. Store-owned pages are collection pages, not page-local.** They already keep a decision across requests in `projection_decision` in `collection_store/governance.py`. This change leaves that cache alone.
- **P4. The lexical store never sees an identity when there are no tombstones.** In `release_walk_filter`, the `owned` branch wraps `keep` in a plain lambda. The lambda drops the `Admission`, so `admission_of(visible)` is None and nothing is published.
- **P5. Admission-only outcomes are not disclosures today.** The lexical store reuses published verdicts with no outcome (the published-verdict reuse in `lexstore.py`). `HeldVerdicts` holds no refusal, and the final guard decides served units afresh. The `disclosure-evidence` capability says ungoverned L6 recall produces no receipt, and today's per-candidate "released" rows for ordinary pages contradict it. Only the bound writer's `judge_kept` bars kept verdicts from receipting requests.
- **P6. An empty policy cannot hold owner-targeted or outside-purpose rules.** It has no rules, so it blocks nothing. A read view needs a scope that it serves, so a read view arrives only through the connector ceiling, which the identity already names.
- **P7. The store stamp moves on every commit.** The `page_cut` values in `governed_views.py` hold the store revision and its token. Both move on every commit, derivation and registry batch. `page_cut` returns None for an unfiltered caller. So a kept verdict cannot key on the store stamp and does not need to: a page-local verdict names the page's own bytes.

## Goals / Non-Goals

**Goals:**

- A warm repeat request of an owner under an empty policy decides no ordinary page live.
- A warm repeat request reads and hashes no ordinary page for a receipt.
- The admitted set, the unit verdicts, the projection and the guard's receipts are identical warm and cold.

**Non-Goals:**

- No change to any release level, to any collection page's decision, or to the final guard.
- No new stored state.
- No change for an owner under a non-empty policy.

## Decisions

### D1. The release-admission identity accepts an empty policy

`_release_admission_identity` in `governance/egress.py` stops refusing `policy.empty`. It keeps refusing a bound writer, a blocked policy, an unresolved caller and any authorization session. When the policy is empty, it adds the collection layer roots (`collection_store.ownership._layer_roots()`) to the tuple. The identity then closes over the fingerprint, the grants hash, the audience, the purpose, the connector boundary (ceiling and read view), the tombstones and the layer placement. It does not name the store revision.

Reason. Every consumer publishes only where `_page_local_path` proves the page. That function refuses a collection-layer path, a RAW-marked path, a payload-tree path and any bound writer. The class route excludes collection layers (`page_admission.py`). The `Admission` docstring in `published_admission.py` never lists an empty policy as a reason for None. So the empty-policy refusal protects nothing that the page-local proof does not already protect. The layer roots join the tuple because a file page can become store-owned with no byte change, and an empty policy has no fingerprint that would move with it. A change of layer placement then retires every kept verdict.

### D2. The held-unit read accepts an empty policy

`_HeldRead.open` drops its early return on `policy.empty`. The page-local unit test of the remember path stays as it is.

Reason. D1 makes the identity available. The early return only repeated the identity's old refusal, and it hid the purpose read. The unit test that decides which units may be held is a separate guard and stays.

### D3. The `owned` branch keeps its admission

In `release_walk_filter`, the `owned` branch returns a subclass of `AdmittedPredicate`. Its `__call__` is the existing fast lambda, and its `.admission` is `keep`'s admission. It is not a `CallerRelease`, so the page-cut route and the unfiltered-caller route stay off.

Reason. This fixes P4. A subclass keeps the one fast path that disjoint files use today and lets the lexical store see the identity. A `CallerRelease` would also tell readers that the predicate is the request caller's whole decision. That claim is false here, because the lambda defers collection paths to the store.

### D4. The held fast-evidence path refuses collection-layer paths

`_held_fast_evidence` refuses any path for which `ownership.relevant(rel_path)` is true, after the stat witness check.

Reason. After D1, `reclassify_source.py` produces held report rows under an empty policy. A held row for a collection path must never reach `projection_decision` with `content=b""` (`_decide_path` in `governance/egress.py`). Such a row would let the store decide a page from no bytes. The refusal sends the row down the ordinary full-proof path.

### D5. The context projection keeps its derived parts

In the full-access branch of `project_source` in `context_task.py`, a bounded LRU keeps the tuple `(current, methods, skill, switched_off)` per source. It never keeps page text. The page itself comes from the find corpus cache, as it does today.

The key holds every input that the parts read:

- the vault root, the source ref and the page's `snapshot_hash`;
- the frozen identity of D1;
- the caller's purpose and its restricted bit;
- the roles hash and the status-registry snapshot hash;
- the hash of the selected definitions;
- `date.today()`, because the working-set currency state reads today's date.

A projection enters the cache only when all of these hold:

- `_page_local_path` passes for the source;
- no unit has a `supersedes` relation, because annotation reads the resolver and stored edges that the key does not name;
- every method unit passes the page-local unit test, which the remember path and this cache now share through one helper;
- `methods` is not None.

The admission leg of `project_source` runs live before the lookup. A hit therefore never skips a refusal.

Reason. The page text is the largest part and is already cached elsewhere, so the cache holds only the derived parts. The key names inputs rather than a store stamp because of P7: a stamp that moves on every commit would make the cache cold on every request. Each condition above names an input that the key would not cover.

### D6. What does not change

`_decide_through_store`, the `admission_memo` writer route, the store's kept cache in `projection_decision` and the final guard stay as they are. A bound-writer read beside the store is decided under the store writer. There D1 still returns None and `_page_local_path` refuses, so nothing is kept.

Reason. Collection pages and writers have inputs that no kept verdict here names. The guard is the last decision and must run on every served unit.

### What stays live and why

- **Collection-layer pages.** The store owns their decision. A file page can become store-owned with no byte change.
- **RAW-marked pages.** Their verdict reads a live authorization session and the page's companion.
- **Payload-tree pages.** `_page_local_path` refuses them, so no verdict for them is the page's own.
- **Units that name another page or a prose name.** Their verdict depends on a page that the key does not name.
- **Projections with a supersedes relation.** Annotation reads the resolver and stored edges.
- **Any request under a bound writer or an authorization session.** The writer decides from its own operation, and a session reads time.
- **Every refusal and the final guard with its receipts.** A refusal that a retry could lift must not outlast the retry.

### Receipts decision

This change follows the existing `disclosure-evidence` requirement that ungoverned L6 recall produces no receipt. A steady-state activation of an owner under an empty policy stops writing admission-only "released" rows for ordinary pages. The final guard still receipts what it serves under the existing rules, and every governed decision still produces its receipt.

The rejected alternative is to keep writing those rows, with their hashes taken from stored evidence (`page_admission.evidence`, as `_stored_admission_many` does) and no byte re-read. It would remove the byte read but keep the rows. The rows record no disclosure: a policy that has no rules releases nothing below full, and the lexical store already reuses published verdicts with no outcome (P5). Writing them would keep a per-candidate append on every activation, which is the cost that this change removes. It would also keep the contradiction with the `disclosure-evidence` requirement.

## Risks / Trade-offs

- **Receipt delta.** Receipt readers that counted admission-only rows for an owner under an empty policy see fewer rows. This matches P5 and the existing requirement. The final guard's receipts are unchanged, and the differential test asserts that.
- **A future consumer could trust the identity without the page-local proof.** That would break the `Admission` contract, because D1 makes the identity available under an empty policy where it was not. The consumer-side proof, `_page_local_path`, stays the only gate, and the proof module pins each consumer.
- **Held reports go cold once.** A held report row that D4 refuses takes the full-proof path once and is held again afterwards. No result changes.
- **`decide()` with an empty scope set.** The design relies on `decide()` returning full release for an empty scope set under an empty policy. A task checks this before the first step lands.
- **Layer roots in the identity.** A wrong layer-root read would key an ordinary verdict to a stale placement. The differential test moves a page into a collection layer and renames the Knowledge Base root.
- **Cache staleness in D5.** A missing key input would serve a stale projection. The test varies each named input once.
- **Scale and performance.** The change removes per-candidate work from a repeated request. The LRU has a fixed bound and holds no page text. No new unbounded structure or query is added.

## Proof

The new module `tests/test_empty_policy_kept_admission.py` runs against a temporary store-mode vault with an enrolled collection store and an empty `_Governance`. It follows the differential method of this repository: each case runs once warm and once cold with every cache cleared, and asserts the same admitted set, the same unit verdicts, the same projection and the same guard receipts.

Cases:

1. An ordinary edit followed by the owner's next request (read-your-writes).
2. A tombstone added and removed.
3. A RAW mark added.
4. A page moved into a collection layer.
5. A Knowledge Base root rename.
6. A stale collection render (live 0).
7. An unreadable page.
8. The first policy file added.
9. A connector ceiling or read view changed.
10. A purpose changed.
11. A restricted caller.
12. A bound-writer request.
13. A unit that links a collection page.
14. A page with a `supersedes` relation.
15. A roles change.
16. A status-registry change.
17. A date rollover.
18. An LRU eviction.

Two further assertions run on a warm repeat:

- No ordinary page is decided live (the `_live` span counts 0).
- `_receipt_bytes` is not called for the carry candidates.

The proof is this one module. The high-level check is the warm-versus-cold equality over the cases above. No model judgement is involved, so no real-model run applies.

## Rollback

Each of D1 to D5 reverts on its own, and a revert restores the earlier behaviour for its part:

- D1 reverted: the identity refuses an empty policy again, so nothing publishes and nothing is reused. D2, D3 and D5 then do no harm, because each needs an identity.
- D2 reverted: held units are not read for an empty policy.
- D3 reverted: the lexical store sees no admission for the `owned` branch again.
- D4 reverted: revert it with or after D1, never alone, because D4 guards a row that D1 makes possible.
- D5 reverted: the projection is rebuilt on every request.

No stored data changes. The kept verdicts, the LRU and the held rows live in process memory or in derived state that an older build ignores or rebuilds.
