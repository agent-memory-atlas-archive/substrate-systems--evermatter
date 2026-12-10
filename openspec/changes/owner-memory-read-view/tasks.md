## 1. Pure logic

- [ ] 1.1 Add `serves_view` to the closed scope fields and compile it. Refuse a policy in which two scopes serve one kind. Verify: compile tests for none, one and two serving scopes, and a membership test after a policy edit.
- [ ] 1.2 Make the ceiling one value that holds the denied scopes and the view scope (design D4). Return it from one accessor, and make `denied_scopes` private to it. Make `permits_scopes`, `_ceiling_gate`, `unrestricted`, `release_view` and the three identities read it. Verify: unit tests for the owner with no connector configuration, a fenced caller, and pages inside and outside the view.
- [ ] 1.3 Decide a write under a view from two checks: the caller's write ceiling without the view, then the view scope (design D6). Verify: unit tests for the owner, a restricted connector inside the view scope, and a result outside it.
- [ ] 1.4 Record the optional state compatibility ID `read-views-v1` before a policy commit that leaves a `serves_view` scope. Drop it after a commit that leaves none. Add it to the closed catalog and the supported list (design D11). Write failing tests first. The first scope records the ID, a second keeps it, and removing the last drops it. A catalog without the ID reports it as unrecognized. Verify that every path that publishes a policy, a governance restore included, runs through the commit.

## 2. Binding, refusals and discovery

- [ ] 2.1 Read and check the key in the MCP wrapper. Bind it with `with_read_view` in the request scope, and refuse `READ_VIEW_UNKNOWN` before the leaf runs. Verify: the malformed-value and reserved-kind scenarios, and a call without the key.
- [ ] 2.4 Refuse `READ_VIEW_UNSUPPORTED` in the wrapper for an operation that does not declare `read_views`. Verify: the `govern_memory`, `maintain_memory`, `capture_source` and other `manage_memory` operation scenarios.
- [ ] 2.2 Refuse `READ_VIEW_UNDECLARED` when no scope serves the kind. Verify: the undeclared scenario returns the refusal, not an empty result.
- [ ] 2.3 Echo the view in the result `_meta`, and reserve its bytes in the page budget. Declare the `read_views` feature per door operation, by the rule in design D1, and add the served kinds to the service contract. Verify: a contract test, an echo test, and a test that fails when a write declares the feature without its write sample.

## 3. Read paths

- [ ] 3.1 Route a caller under a view through the store-mode filter: `release_basis`, `scope_set_level`, the admitted view's fill and its kept-cut key. Route the file-mode restricted caller the same way.
- [ ] 3.2 Audit every reference to `unrestricted_content_access` and every comparison with `OWNER_AUDIENCE` that decides disclosure. Make each one see the view, or record why it decides no disclosure. Verify: the audit list in the delivery evidence.
- [ ] 3.5 Move every reader of `snapshot(` and `denied_scopes(` to the accessor (design D4). This covers `decide_scopes`, the structured collection decisions, `egress.py:3161-3162, 10349-10359` and `vocabulary_auxiliaries.py:424-425`. Verify: `git grep` finds no `denied_scopes(` call outside the accessor, and the collection-row scenario passes.
- [ ] 3.3 Withhold shared derived items with an outside contributor. Strip pointers to outside pages in the reference gate. Count admitted pages only in walks. Keep rank features that read another page on admitted pages, or off under a view.
- [ ] 3.4 Refuse passage search under any view. Bind the view into continuation tokens and into every verdict and result cache key. Verify: the token and cache scenarios.

## 4. Writes

- [ ] 4.1 Under a view, decide each write with two checks (design D6). First, apply the caller's write ceiling without the view, with its existing refusals. Second, refuse `READ_VIEW_WRITE_OUTSIDE` when the resulting page leaves the view scope. Verify: the write scenarios, including the restricted writer, and that an outside target refuses as a missing one.

## 5. Narrow vector read

- [ ] 5.1 On `service-v1`, read only the admitted rows by primary key when the admitted set is within the named bound. Do it in the vector lane and the unit lane. Verify: a test that compares hits with the full scan, ties included.
- [ ] 5.2 Time a view search on the passage reference corpus with a few hundred memory notes. Time it before and after 5.1 on one instrument. Set the bound from the result. Verify: the run file in the delivery evidence.
- [ ] 5.3 Time `browse_memory`, `viewer_map` and `recall_context` under the view on the same corpus. Time the same reads for a fenced owner, the existing filtering path, on the same instrument. Verify: no view read costs more than its fenced-owner read, and the run file is in the delivery evidence.

## 6. Proof

- [ ] 6.1 Add the view arm to the store visibility parity harness: FULL against TWIN under `owner_memory`. Put structured collection rows inside and outside the view in the fixture. Call through an MCP client session on a started server. Use the hostile arguments and canaries of the differential scenario. Add a write sample for each write that declares `read_views` (design D10). Run it in store mode and in file mode. Verify: it fails on the base commit and passes here.

## 7. Delivery

- [ ] 7.1 Add the user note under `user-notes/`. State that the declared scope makes an empty policy non-empty for every caller, with its effects (design Migration Plan step 2). State that a note written under the view can wait for its derivation. State that a declaring cell cannot run a release before this one until the owner removes the scope.
- [ ] 7.4 Add the read-view floor to the list under "Never withdraw below a cell's state floor" in `docs/runbooks/cloud-platform-deploy.md`. Name the release that records it. State that removing the last `serves_view` scope drops it.
- [ ] 7.2 Run the full test suite and `openspec validate owner-memory-read-view --strict`.
- [ ] 7.3 After release, confirm on a disposable cell that a service caller sees the `read_views` feature and the echo. Do not archive this change before it.
