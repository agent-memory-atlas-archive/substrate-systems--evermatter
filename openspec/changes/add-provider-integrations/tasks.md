# Tasks

The first delivery covers sections 1 to 4 and holds no credentials. The second delivery covers section 5. It holds credentials, so it gets the risk lens and two review passes.

## 1. Terms and economics (done before this change)

- [x] 1.1 Read the first row's provider terms (effective 2026-12-01) and its public API documentation. Record the result in design D2 and in the row's `terms`.
- [x] 1.2 Write the unit-economics line: keyless delivery costs €0 per user on the personal server; Cloud delivery costs whatever the provider's agreement prices it at.
- [x] 1.3 Settle the inbound source: the first row's keyed user API reaches only data stored in that provider, so it is no inbound source of listening data unless a future agreement widens it.

## 2. Registry and contract

- [ ] 2.1 Test the registry declaration: each closed value parses; an unknown value, a row without `terms`, and a row whose adapter lacks one of its directions are refused with the field named.
- [ ] 2.2 Test the overlay rules: a binding to a collection with a field map is accepted; a widened direction, endpoint, limit or deployment state is refused.
- [ ] 2.3 Add the registry declaration, the loader and the adapter contract, with the transport passed in.
- [ ] 2.4 Add the core pack with the first row. Note in the pack comment that `add-domain-packs` moves it and deletes the core copy.

## 3. Outbound delivery

- [ ] 3.1 Add a test transport that refuses every live request, and use recorded responses in every adapter test.
- [ ] 3.2 Test the adapter against recorded responses: a valid send returns the link and its expiry; every request path is a row endpoint; a 429 stops sends until `Retry-After` and the reply names the retry time.
- [ ] 3.3 Test the limiter: one limiter per scope, shared by the process for a `client-address` limit, with no spread across addresses or keys.
- [ ] 3.4 Test the review: no send without a token, a token bound to the mapped rows' digest so changed rows under the same name need a new preview, a changed destination needing a new preview, the bound and field refusals before any request, and a direct question where the client supports form elicitation.
- [ ] 3.5 Test the delivery record on the list's collection item, and that a send from a collection that cannot hold it succeeds and says that the delivery was not recorded and why.
- [ ] 3.6 Test that no reply, tool text or request field claims endorsement, and that the sender field names Evermatter.
- [ ] 3.7 Add the adapter, the `providers.send` door operation, the preview and review, and the delivery record.
- [ ] 3.8 Add the provider rows to the capability listing of `sources.by_url` with no argument, and test that an `"off"` row shows its reason and its send refuses with it.
- [ ] 3.9 Regenerate the MCP schema fixtures, the tool-surface contract and the hosted renders; test that the public tool list is unchanged; raise `tests/test_tool_schema_budget.py` deliberately for the two new door-enum entries, `providers.send` and `providers.connect`; `tests/test_mcp_schema_fidelity.py` and `tests/test_tool_surface_contract.py` pass.

## 4. File import

- [ ] 4.1 Test a mapping-only file import on a synthetic export: item counts equal the export's rows, and a second run adds no item.
- [ ] 4.2 Test a synthetic plays file above 100,000 rows into the summary-mode shape: totals match the file. This needs the collection store.
- [ ] 4.3 Add adapter code for file import only where a mapping cannot describe the export.
- [ ] 4.4 Real-model check on the subscription: an agent previews a list, shows it to the person, and sends only after approval; it refuses to send a list of 250 items.
- [ ] 4.5 Add a user note for sending a list to a provider.

## 5. Inbound pull (second delivery)

- [ ] 5.1 Before adding an inbound row, read that provider's terms and record them in the row. Add no inbound pull where the terms bar a durable copy or bulk retrieval.
- [ ] 5.2 Test credential custody: the CLI connect and disconnect, encryption in the service state root, and no credential in tool arguments, replies, pages, logs, exports or vault backups.
- [ ] 5.3 Test the connect link: sent by URL elicitation where the client supports it, returned in the reply otherwise, single-use, bound to the caller, refused after expiry, and never carrying a credential.
- [ ] 5.4 Test pages as members on synthetic fixtures: each page is a preserved member fed to the import job; the cursor moves only after the import log holds the member; a crash before the cursor moves repeats the fetch and adds no row; two overlapping pulls leave no gap and no duplicate.
- [ ] 5.5 Test deletions as later members: the member repeats the last-known fields read by item key, they survive the import beside `removed_at_provider`, no row is removed, a rebuild from the members reproduces it, and a deletion for an unknown key writes nothing.
- [ ] 5.6 Test that an item in two members maps to one item key and adds no row, that no pull scans the collection, that its one read is the keyed query on the natural key, and that no pull writes through a row tool.
- [ ] 5.7 Test reconnection: a revoked and renewed token resumes from the stored cursor; the import log names the row, the connection and the pull time for each member.
- [ ] 5.8 Add the credential store, the CLI commands, `providers.connect` and its connect page, the scheduler on the job store and the first inbound adapter, for a service with a full export file and a per-user token API with paged history.
- [ ] 5.9 Test that Cloud cells list no inbound row as available, and that the listing names the missing custody design as the reason.
- [ ] 5.10 Record design D10's Cloud custody requirements as the acceptance list for any future Cloud custody change.
