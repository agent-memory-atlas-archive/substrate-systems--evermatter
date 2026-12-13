## 1. Changes below the service commands

- [x] 1.1 Add an optional `expected_hash` to `replace.replace`, not to `op_replace_memory` (design D3). When it is set, use it as the predecessor guard, and refuse a mismatch at the check and at the batch write with `STALE_EDIT`. Keep `STALE_SUPERSEDE` when it is unset. Verify: unit tests for a match, a change before the check and a change during the batch write; the generated schema of `op_replace_memory` is unchanged. Evidence: `uv run pytest tests/test_replace.py tests/test_mcp_schema_fidelity.py` passes 36 tests, including the four new `expected_hash` cases; `tests/fixtures/mcp_tool_schemas.json` is unchanged.
- [ ] 1.2 Make an exact create replay return the note it made (design D5). Catch `DRAFT_ALREADY_COMMITTED` in the create path and return `already_committed: true` with the note's path and ref. Verify: a unit test that commits a draft, resends it, and finds one note and the reply.

## 2. Service commands

- [ ] 2.1 Register the four service commands of design D1 with the `service` surface, no aliases, and the features `guarded_notes` and `read_views`. Add the `notes` area and the four door operations. Verify: a discovery test lists `guarded_notes`; a listing test finds no `notes.*` name; a door call to each operation answers.
- [ ] 2.2 Give each command exactly the request and reply fields of the design D1 table. Verify: the unknown-field scenario, and a test that compares each command's published fields with the table.
- [ ] 2.3 Build `notes.read` over `read_memory_stored` with the D1 reply fields. Verify: the read and history scenarios through the MCP door.
- [ ] 2.4 Build `notes.create` over `op_remember` (design D4 and D5). Build `notes.supersede` to run `_replacement_predecessor_hash` before `replace.replace` (design D1). Require the draft fields on a commit. Pass the review fields through. Verify: the preview, commit, missing-identity, reviewed-none, replay and restricted-connector scenarios through the MCP door.
- [ ] 2.5 Refuse with `VOCABULARY_DECISION_REQUIRED` when the leaf returns a vocabulary preparation, and carry the preparation in the refusal's details (design D4). Verify: the vocabulary scenario.
- [ ] 2.6 Build `notes.set_status` over `op_edit_memory` with `patch_frontmatter` on `status`, `expected_hash` and the review fields. Check the declared statuses and the `superseded` class in the service command, not in the edit leaf (design D6). Verify: the status and restore scenarios through the MCP door; the existing edit tests pass unchanged.
- [ ] 2.7 Return `content_hash` in each create and supersede reply, recorded in the draft's receipt at commit and read from it on replay (design D8). Add `current_content_hash` to a replay when the note's hash differs. Return the written file's hash for `notes.set_status`. Verify: the create-then-transition and replay-after-edit scenarios, and the replay scenarios check the hash.
- [ ] 2.8 Run the write checks in the order of design D7. Run target admission before the dispatcher's key replay, with the route's `bypass_generic_replay`. Verify: the three check-order scenarios.
- [ ] 2.9 Keep a preview out of the idempotency store (design D4). Verify: the scenario where a preview and its commit share one key.
- [ ] 2.10 Keep the three write commands out of the busy intake and give them no custody (design D9). Verify: the busy scenario, with no intake row after the call.
- [ ] 2.11 Refuse a note text over `guarded_note_text_bytes` with `CONTENT_TOO_LARGE` (design D12). Publish the limits `guarded_note_text_bytes` and `guarded_note_history_page` in the service contract. Verify: the bound scenario, and a text at the bound that passes.

## 3. Read views

- [ ] 3.1 Add a sample for each of the four operations to the read-view differential run (`owner-memory-read-view` D10). Give each write sample an outside target and a result outside the scope. Verify: the run passes, and it fails when a sample is removed.
- [ ] 3.2 Apply both read-view write checks to each write and its preview. Verify: the create-outside, outside-read, status-leaves-view and read-after-create scenarios, the last in store mode.

## 4. Discovery barrier

- [ ] 4.1 Add the byte copy `src/evermatter/_contracts/upgrade-barriers-v1.json`. Extend `tests/test_upgrade_barriers.py` to keep it equal to the source. Verify: the test fails when the copy differs.
- [ ] 4.2 Report `upgrade_barrier` in discovery from the copy, read once at composition (design D11). Verify: the five barrier scenarios, each on a temporary barrier file.
- [ ] 4.3 Name the package copy in the barrier section of `CONTRIBUTING.md`. Verify: the section names both copies and the tests that keep them equal.

## 5. Delivery

- [ ] 5.1 Put `User note: none` in the pull request body. The operations are service-only, and the typed tools, their schemas and agent listings do not change. Verify: the `User note decision` check passes, and task 1.1's schema test holds.
- [ ] 5.2 Run the full test suite and `openspec validate add-guarded-note-operations --strict`. Verify: both pass.
- [ ] 5.3 After release, call each operation on a disposable cell as a service caller, under `owner_memory`, and read discovery. Verify: `guarded_notes`, `read_views` and `upgrade_barrier` appear, and each operation answers its main scenario.
