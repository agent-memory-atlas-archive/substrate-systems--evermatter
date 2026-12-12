# Tasks

## 1. Registries

- [ ] 1.1 Test the two registry declarations: a known `reader`, `required`, `per_file_choice`, `retention`, `declarable`, `default_for` and column person kind parses; an unknown value, a duplicate default and a vault overlay that adds a `reader` are refused with the field named.
- [ ] 1.2 Add the `enrichments` pack with the nine shipped kinds and its declaration, with the closed `reader` and `per_file_choice` sets. Mark only `original` as required, and give `diarization` the `diarize` choice.
- [ ] 1.3 Add the `legal-bases` pack with the six labels, the `columns` person kinds and the route defaults of design D9. Ship `tdm-temporary` with `keep-original` and only `owned-or-licensed` declarable. Say in the pack comment that a deleting default waits on the owner.

## 2. Provenance at filing

- [ ] 2.1 Test filing for each intake route in design D9: each writes the `acquisition` block with route, UTC time, actor, label, opt-out results, request and `limited_by`; a correction leaves the block unchanged.
- [ ] 2.2 Write the `acquisition` block in `add.add` and the link-only path of `link_save.py`; add an enrichment's own provenance entry when its derivative lands.
- [ ] 2.3 Test the opt-out fields for `robots.txt`, TDMRep, the `tdm-reservation` header and the `tdm-reservation` meta tag, and that `why_captured` keeps only the caller's reason.
- [ ] 2.4 Store the opt-out results as fields in `link_acquisition.py` and stop appending them to `why_captured`.
- [ ] 2.5 Test that every stored hash and signature in provenance and receipts carries its algorithm identifier.

## 3. State and capability reads

- [ ] 3.1 Test the state read on five fixture Sources: link-only, transcript only, full upload, upload without a speaker engine, and failed job. Link-only and transcript-only read `complete: false` and `settled: true`. Each reply names each entry that is not `present` in its first line.
- [ ] 3.2 Test the live states: queued, running, failed, each typed blocked reason in `media_jobs.py` mapped as design D3 says, a NULL reason and an unknown reason as `unknown`, and an unreadable job store that answers `unknown`.
- [ ] 3.3 Add `source` to `sources.by_url`, the stored record on `url` replies, the live states for a `source` read, the listing with no argument, and the refusal of both arguments.
- [ ] 3.4 Add the `connection` block from the pack rows, the deployment column and overrides, and the engine set, with one outcome per content-type row when no host row matches. Add the provider rows to the listing.
- [ ] 3.5 Test that a `source` read touches only its own Source's records: count the reads on a generated vault of 10,000 Sources and on one of 10 Sources, and require equal counts. Test that the listing reads no vault content.

## 4. Save fields

- [ ] 4.1 Test `wants`: the per-kind reply, a kind queued when its engine is on and `on_request` lists it, a kind not queued with each reason, `diarization` stored as the `diarize` choice whatever `on_request` holds, the refusal of `diarize: false` beside it, the stored request, the refusal of an unknown kind, and that `wants` and `metadata` keep a `url`-only call a fetch request.
- [ ] 4.2 Test `metadata`: the closed keys, the length bounds, the ISO 8601 date and its refusal, the `supplied_by` marker and the read label.
- [ ] 4.3 Add `wants`, the `on_request` deployment setting (shipped empty) and `metadata` to `save_source`, and route a kind with a `per_file_choice` to that choice; raise the description budget in `tests/test_tool_schema_budget.py` deliberately.
- [ ] 4.4 Regenerate the MCP schema fixtures, the tool-surface contract and the hosted renders; `tests/test_mcp_schema_fidelity.py` and `tests/test_tool_surface_contract.py` pass.
- [ ] 4.5 Change the ingest and media workflow skills to pass supplied creator and date in `metadata`, and to read a Source's state with `source`; regenerate the skill contract and the plugins.

## 5. Labels, retention and tenants

- [ ] 5.1 Test label selection for each route of design D9 in each column and person kind, `unlabelled` for an unlisted route, a declaration accepted through `declarable`, the refusal of a label that is not declarable, and that no label choice reads the upload's content.
- [ ] 5.2 Test `delete-after-derivation` through a vault overlay: deletion after every applicable enrichment settles, the receipt's keyed digest and copy expiry date, the `original` entry, and no deletion of Sources filed before the setting changed.
- [ ] 5.3 Add label selection at filing and the three retention behaviours.
- [ ] 5.4 Test and add the person kind from the column in `cellctl`, the upload-label check on a column change, and a reconcile that renders a cell with a missing label and reports it in status.
- [ ] 5.5 Test that two vaults saving one address fetch twice and keep two copies, and that a SHA-256 match never crosses vaults.

## 6. Takedown and Cloud custody

- [ ] 6.1 Test the takedown command: one Source disabled on every surface, the record, the tenant notice, a notice without a resolvable item answered without a search, and a vault the operator cannot read handled through a visible reference only.
- [ ] 6.2 Add the `cellctl` takedown command and its record.
- [ ] 6.3 Test that no control-plane schema holds a Source's content, title, address or acquisition query: save a canary title on a test cell and search the control database for it.
- [ ] 6.4 Test that every job record for this work stored outside the cell is ciphertext.
- [ ] 6.5 Add the broker line to the Cloud privacy text before this change ships on Cloud: the operator can see each fetched address and its content. Record the tunnel requirement for a vault the operator cannot read in that mode's design.

## 7. Proof and delivery

- [ ] 7.1 Real-model check on the subscription: an agent calls `sources.by_url` before a save, relays "link only" and "transcript only", never calls a link-only or transcript-only Source complete, names the entries that are not `present`, and labels supplied metadata. Evidence: a private run record, noted in the PR.
- [ ] 7.2 Add a user note for the state read.
- [ ] 7.3 Send the pull request to the owners of link acquisition and of uploads when it opens.
- [ ] 7.4 Before archiving, re-check the `sources.by_url` wording against `acquire-sources-from-links` and any newer change that touches it.
