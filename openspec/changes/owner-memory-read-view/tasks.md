## 1. Pure logic

- [ ] 1.1 Add `serves_view` to the closed scope fields and compile it. Refuse a policy in which two scopes serve one kind. Verify: compile tests for none, one and two serving scopes, and a membership test after a policy edit.
- [ ] 1.2 Make the ceiling one value that holds the denied scopes and the view scope (design D4). Make `permits_scopes`, `_ceiling_gate`, `unrestricted`, `release_view` and the three identities read it. Verify: unit tests for the owner with no connector configuration, a fenced caller, and pages inside and outside the view.

## 2. Binding, refusals and discovery

- [ ] 2.1 Read and check the key in the MCP wrapper. Bind it with `with_read_view` in the request scope, and refuse `READ_VIEW_UNKNOWN` before the leaf runs. Verify: the malformed-value and reserved-kind scenarios, and a call without the key.
- [ ] 2.2 Refuse `READ_VIEW_UNDECLARED` when no scope serves the kind. Verify: the undeclared scenario returns the refusal, not an empty result.
- [ ] 2.3 Echo the view in the result `_meta`, and reserve its bytes in the page budget. Declare the `read_views` feature on the read commands, and add the served kinds to the service contract. Verify: a contract test and an echo test.

## 3. Read paths

- [ ] 3.1 Route a caller under a view through the store-mode filter: `release_basis`, `scope_set_level`, the admitted view's fill and its kept-cut key. Route the file-mode restricted caller the same way.
- [ ] 3.2 Audit every reference to `unrestricted_content_access` and every comparison with `OWNER_AUDIENCE` that decides disclosure. Make each one see the view, or record why it decides no disclosure. Verify: the audit list in the delivery evidence.
- [ ] 3.3 Withhold shared derived items with an outside contributor. Strip pointers to outside pages in the reference gate. Count admitted pages only in walks. Keep rank features that read another page on admitted pages, or off under a view.
- [ ] 3.4 Refuse passage search under any view. Bind the view into continuation tokens and into every verdict and result cache key. Verify: the token and cache scenarios.

## 4. Writes

- [ ] 4.1 Return a write ceiling under a view, with the view scope as the writable scope. Admit a create whose proposed page belongs to the view scope. Refuse `READ_VIEW_WRITE_OUTSIDE` for a result outside it. Verify: the three write scenarios, and that an outside target refuses as a missing one.

## 5. Narrow vector read

- [ ] 5.1 On `service-v1`, read only the admitted rows by primary key when the admitted set is within the named bound. Do it in the vector lane and the unit lane. Verify: a test that compares hits with the full scan, ties included.
- [ ] 5.2 Time a view search on the passage reference corpus with a few hundred memory notes. Time it before and after 5.1 on one instrument. Set the bound from the result. Verify: the run file in the delivery evidence.

## 6. Proof

- [ ] 6.1 Add the view arm to the store visibility parity harness: FULL against TWIN under `owner_memory`. Call through an MCP client session on a started server. Use the hostile arguments and canaries of the differential scenario. Run it in store mode and in file mode. Verify: it fails on the base commit and passes here.

## 7. Delivery

- [ ] 7.1 Add the user note under `user-notes/`.
- [ ] 7.2 Run the full test suite and `openspec validate owner-memory-read-view --strict`.
- [ ] 7.3 After release, confirm on a disposable cell that a service caller sees the `read_views` feature and the echo. Do not archive this change before it.
