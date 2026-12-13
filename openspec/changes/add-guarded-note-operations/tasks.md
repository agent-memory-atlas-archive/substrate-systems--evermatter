## 1. Leaf changes

- [ ] 1.1 Add an optional `expected_hash` to `replace.py` (design D3). When it is set, use it as the predecessor guard, and refuse a mismatch at the check and at the batch write with `STALE_EDIT`. Keep `STALE_SUPERSEDE` when it is unset. Verify: unit tests for a match, a change before the check and a change during the batch write; the existing replace tests pass unchanged.
- [ ] 1.2 Make an exact create replay return the note it made (design D5). Catch `DRAFT_ALREADY_COMMITTED` in the create path and return `already_committed: true` with the note's path and ref. Verify: a unit test that commits a draft, resends it, and finds one note and the reply.
- [ ] 1.3 Check the target of a guarded `patch_frontmatter` on `status` (design D6). Refuse a status that the note type does not declare, and a status of the `superseded` class. Write nothing for a status equal to the current one. Verify: unit tests for a declared status, an undeclared status, a `superseded` status and an unchanged status.

## 2. Service commands

- [ ] 2.1 Register the four service commands of design D1 with the `service` surface, no aliases, and the features `guarded_notes` and `read_views`. Add the `notes` area and the four door operations. Verify: a discovery test lists `guarded_notes`; a listing test finds no `notes.*` name; a door call to each operation answers.
- [ ] 2.2 Build `notes.read` over `read_memory_stored` with the fields of design D7. Take exactly one of `path` and `unit_ref`. Verify: the read, history and supersession-link scenarios through the MCP door.
- [ ] 2.3 Build `notes.create` and `notes.supersede` over `op_remember` and `op_replace_memory` (design D4 and D5). Require the draft identity on a commit. Leave out `vocabulary_decision` and `suggestions`. Test the draft identity before the hash guard. Verify: the preview, commit, missing-identity, vocabulary and replay scenarios through the MCP door.
- [ ] 2.4 Build `notes.set_status` over `op_edit_memory` with `patch_frontmatter` on `status` and `expected_hash`. Verify: the status and stale-hash scenarios through the MCP door.
- [ ] 2.5 Keep a preview out of the idempotency store (design D4). Verify: the scenario where a preview and its commit share one key.
- [ ] 2.6 Keep the three write commands out of the busy intake and give them no custody (design D8). Verify: the busy scenario, with no intake row after the call.
- [ ] 2.7 Refuse a note text over `guarded_note_text_bytes` with `CONTENT_TOO_LARGE` before any other check (design D11). Publish the limits `guarded_note_text_bytes` and `guarded_note_history_page` in the service contract. Verify: the bound scenario, and a text at the bound that passes.

## 3. Pending writes

- [ ] 3.1 Record the target key on a row when the intake queues it, through `write_intake_target.key` (design D7). Verify: a queued edit of a page carries the page's target key.
- [ ] 3.2 Add a partial index on open rows by target and one on open `update` and `append` rows without a target key. Read at most six rows by index under the pending-read bound. Report `complete`, `incomplete` or `unknown`. Verify: the queued-edit, missing-key and busy-store scenarios; `EXPLAIN QUERY PLAN` shows both lookups use their index.
- [ ] 3.3 Count only rows whose target the view admits when a view applies. Verify: a read under `owner_memory` omits a row that targets an outside note.

## 4. Read views

- [ ] 4.1 Add a sample for each of the four operations to the read-view differential run (`owner-memory-read-view` D10). Give each write sample an outside target and a result outside the scope. Verify: the run passes, and it fails when a sample is removed.
- [ ] 4.2 Apply both read-view write checks to each write and its preview. Verify: the create-outside, outside-read and status-leaves-view scenarios.

## 5. Discovery barrier

- [ ] 5.1 Add the byte copy `src/evermatter/_contracts/upgrade-barriers-v1.json`. Extend `tests/test_upgrade_barriers.py` to keep it equal to the source. Verify: the test fails when the copy differs.
- [ ] 5.2 Report `upgrade_barrier` in discovery from the copy, read once at composition (design D10). Verify: the five barrier scenarios, each on a temporary barrier file.
- [ ] 5.3 Name the package copy in the barrier section of `CONTRIBUTING.md`. Verify: the section names both copies and the tests that keep them equal.

## 6. Delivery

- [ ] 6.1 Put `User note: none` in the pull request body. The operations are service-only, and no agent listing names them. Verify: the `User note decision` check passes.
- [ ] 6.2 Run the full test suite and `openspec validate add-guarded-note-operations --strict`. Verify: both pass.
- [ ] 6.3 After release, call each operation on a disposable cell as a service caller, under `owner_memory`, and read discovery. Verify: `guarded_notes`, `read_views` and `upgrade_barrier` appear, and each operation answers its main scenario.
