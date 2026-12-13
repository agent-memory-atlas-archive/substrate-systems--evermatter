# Design

## Context

See proposal.md for the need. Paths are relative to `src/evermatter/` unless they start with `tests/`, `infra/` or `openspec/`. Line numbers are at `26e1ce0b3e`.

The pieces exist as agent-facing leaves:

- `read_memory_stored` returns a page's text and `content_hash`, and one page of revision history (`commands.py:9236`, history at `:9396-9401, 9426-9430`). `compiled_history.read` pages its history with a continuation and reports `retained`, `incomplete` or `unavailable` (`compiled_history.py:590-609`).
- `op_remember` and `op_replace_memory` take `validate_only` and a draft identity: `draft_id`, `draft_hash` and `draft_token` (`commands.py:9674, 10065`).
- `op_edit_memory` takes a `patch_frontmatter` operation with `expected_hash` (`edit_operations.py:102-106`). A mismatch refuses with `STALE_EDIT` (`edit.py:740-751`). The status map answers it with 409 (`cli_ops.py:253, 624-632`).
- An explicit idempotency key replays the first result for 24 hours (`writer_lease.py:177, 6224-6252`). A key reused for other arguments refuses with `IDEMPOTENCY_KEY_REUSED`.
- A service command has the `service` surface. It stays callable through its door and no agent listing names it (`command_surface.py:361-364, 487-493`). Its `mcp_meta` declares its features, and discovery reads them (`cell_identity.py:45-59`).
- Door operations are named `<area>.<action>` (`public_surface.py:1-11, 62-77`). The Source operations are the model: `sources.inventory`, `sources.reserve_capture`, `sources.erase` (`operation_entries.py:920-929`).

The change `owner-memory-read-view` declares the read view on these four operations (its design D1, D5, D6 and D10). This change makes the declaration and applies those rules.

## Goals / Non-Goals

**Goals:**

- A service caller reads a note and changes it only if the note still holds the version it read.
- A retry after a lost reply never makes a second note and never reports a conflict for the caller's own landed write.
- A caller learns from one read whether another write to the note may still apply.
- A caller learns which upgrade barrier the running release is past.

**Non-Goals:**

- A listing of many notes in one call.
- A status transition replay after the idempotency key expires.
- Rendering on the HTTP service profile of `add-service-cell-contract`.
- A change to typed tools, agent listings or the kept-save rules of `keep-every-write-attempt`.

## Decisions

### D1. Four service commands over the existing leaves

Each operation is one service command with the `service` surface and no aliases, as `reserve_source_capture` is. Its leaf checks its own arguments, then calls the existing leaf. No operation adds a second write path.

| Operation | Door | Command | Leaf it calls |
|---|---|---|---|
| `notes.read` | `inspect_memory` | `read_guarded_note` | `read_memory_stored` |
| `notes.create` | `manage_memory` | `create_guarded_note` | `op_remember` |
| `notes.supersede` | `manage_memory` | `supersede_guarded_note` | `op_replace_memory` |
| `notes.set_status` | `manage_memory` | `set_guarded_note_status` | `op_edit_memory`, `patch_frontmatter` on `status` |

The area `notes` matches the typed tools `create_note` and `supersede_note`. This table is the one place that names the operations; the spec and tasks use these names. In every argument and reply, `text` names the note's body; the service command passes it to the leaf's `content`.

Rejected: declaring the feature on `remember`, `edit_memory` and `replace_memory`. Their arguments change for agents, so the service contract would change with them. The read-view change also refuses a view on the typed note writes.

### D2. One feature, `guarded_notes`

All four commands declare the service feature `guarded_notes` in `mcp_meta`. Discovery lists it from the declarations, with no second list (`cell_identity.py:45-49`). Each also declares `read_views` (D9). A caller that needs the operations checks for `guarded_notes`.

Rejected: one feature per operation. A caller needs all four together, and a cell never serves a subset.

### D3. One stale-hash refusal: `STALE_EDIT`

`notes.supersede` and `notes.set_status` require `expected_hash`. Its value is the `content_hash` that `notes.read` returned: the SHA-256 of the stored file. The comparison uses `page_ids.guard_matches`, as the guarded edit does (`edit.py:740-742`). A mismatch refuses with `STALE_EDIT` and writes nothing.

`notes.set_status` passes `expected_hash` to the edit leaf, which already refuses with this code. `replace.py` gains an optional `expected_hash`. When it is set, it replaces the hash read at call time (`replace.py:585`) as the predecessor guard. A mismatch, at the check or at the batch write, refuses with `STALE_EDIT`. Without it, `replace_memory` keeps `STALE_SUPERSEDE` (`replace.py:298-308`).

`notes.create` takes no hash, because it has no predecessor.

Rejected: a new code such as `STALE_CONTENT_HASH`. It would give one condition a third name beside `STALE_EDIT` and `STALE_SUPERSEDE`. Rejected: `STALE_SUPERSEDE` for both writes. A status transition is an edit, and its leaf already answers `STALE_EDIT`.

### D4. Preview, then commit the previewed draft

`notes.create` and `notes.supersede` take `validate_only`. A preview runs every check of the commit: arguments, the note type and its statuses, relation review, the vocabulary check, both read-view write checks and, for a supersede, the hash guard. It writes nothing to the vault, the intake or the idempotency store. It returns the draft identity and the destination path.

A commit requires the draft identity of its preview. A commit without all three draft fields refuses with `INVALID_DRAFT_TOKEN` before the leaf runs. The leaves already bind a draft token to its destination and predecessor (`relation_review.py:3995-4015`). A required identity gives every commit an exact replay (D5).

Neither operation takes `vocabulary_decision` or `suggestions`. A service caller does not change the owner's vocabulary. A note that needs a new term refuses with `VOCABULARY_DECISION_REQUIRED`, its existing code (`note.py:2104`).

Rejected: an optional draft identity. A commit without one has no replay after the key expires, so a lost reply can make a second note.

### D5. Replay by key, then by draft identity

Two replays apply, in this order:

1. A call with the same idempotency key and the same arguments within 24 hours returns the first result. This is the existing replay (`writer_lease.py:6224-6252`).
2. A `notes.create` or `notes.supersede` sent with a committed draft identity returns the note that the draft made. The reply carries `already_committed: true`, the note's path and its ref. This holds with no key, another key or an expired key.

`notes.supersede` checks the draft identity before the hash guard. The caller's own landed write changed the predecessor, so the guard would refuse it. The existing exact-backlink check stays the test (`replace.py:604-625`). `notes.create` catches `DRAFT_ALREADY_COMMITTED` and returns the note, as `replace.py:680-688` does. `already_committed` is the field name that `replace_memory` already returns.

`notes.set_status` replays by key only. After the key expires, a resend with the old hash refuses with `STALE_EDIT`. The caller reads the status, which shows whether its write landed.

Rejected: a replay record per status transition. The cell cannot prove that a matching status came from this caller, and the read answers the question.

### D6. A status transition sets a declared status

`notes.set_status` takes `path`, `expected_hash`, `status` and `why`. The target status must be one of the statuses that the note's type declares, as a create checks (`note.py:1134-1137`). Otherwise it refuses with `INVALID_NOTE` and names `status`.

It refuses a status whose lifecycle class is `superseded` (`lifecycle_statuses.py:18`) with `INVALID_NOTE`. Supersession needs links on both notes, which only `notes.supersede` writes. A note that is already superseded refuses with `ALREADY_SUPERSEDED` (`edit.py:706-719`). A status equal to the current one writes nothing and returns the current hash.

### D7. The read returns the whole state of one note

`notes.read` takes exactly one of `path` and `unit_ref`, then `history_limit` (1 to 50, default 10) and `history_continuation`. It returns these fields:

- `path`, `ref`, `frontmatter` and `text`, the body.
- `content_hash`: the value that D3 compares.
- `status` and `status_class`, the lifecycle class.
- `supersedes` and `superseded_by`: each linked note's path and ref. A link that does not resolve keeps its path with a null ref.
- `revision_history`: one page from `compiled_history.read`, with its state and continuation unchanged.
- `pending_writes`: see below.

`pending_writes` lists the open intake rows whose target is this note. An open row is queued, applying, kept, or failed with an unknown outcome. Each item carries `state`, `effect` (`create`, `append` or `update`) and `since`. No item carries arguments or a login. The caller may read the note, so it may know that a write targets it. This follows the existing rule for another login's failure notice (`write_intake_kept.py:1557-1561`).

The list shows the five newest rows and sets `more` when others exist. Its own `state` is one of three values:

- `complete`: the lookup finished and the store holds no open `update` or `append` row without a target key.
- `incomplete`: some open `update` or `append` row has no target key, so the list may miss a row.
- `unknown`: the store did not answer within its bound. The list is then empty and is not a result.

Kept and failed rows already carry a target key and an index (`write_intake_kept.py:52, 433-435`). Queued rows carry none (`write_intake.py:3845`). This change records the target key when a row is queued, through the same `write_intake_target.key`. It adds one partial index on open rows by target, and one on open `update` and `append` rows without a key. The lookup is two index seeks under the existing pending-read bound (`write_intake.py:87-88`).

Rejected: listing kept rows only. A queued edit applies later without any caller action, so the list would show a partial state as the whole.

### D8. Service writes never queue and keep no input

The three write commands are not busy-intake commands (`commands.py:17373-17376`) and declare no custody (`operation_entries.py:1105-1117`). A busy cell refuses with `MUTATION_BUSY`. The caller retries with the same idempotency key. An unknown outcome answers `MUTATION_OUTCOME_UNKNOWN`, and the caller reads the note.

Rejected: the custody of the leaf commands. A kept service write has two owners: the caller's retry and the owner's redeem. The caller already holds its input until it confirms the write.

### D9. Each operation declares the read view

Each command declares `read_views` beside `guarded_notes`. Each one adds its sample to the read-view differential run (`owner-memory-read-view` D10). The rules are that change's:

- `notes.read` refuses an outside note as a missing note, for a path and a `unit_ref`. Its history page passes `compiled_history._admitted_entry` (that change's D5).
- Each write passes both checks of that change's D6. The caller could make the write without the view, and the resulting note lies in the view scope. A preview runs the same two checks.
- `pending_writes` counts only rows whose target the view admits.

### D10. Discovery reports the newest upgrade barrier

The cell package carries a byte copy of `infra/contracts/upgrade-barriers-v1.json` at `src/evermatter/_contracts/upgrade-barriers-v1.json`. `tests/test_upgrade_barriers.py` keeps it equal to the source, as the chart test keeps the chart copy (`infra/cellctl/tests/test_platform_chart_headers.py:2663-2664`).

At composition, discovery reads the copy once and compares each entry with `software.version`. It reports one field:

```json
"upgrade_barrier": {"state": "observed", "version": "1.4.0",
                    "entries": [{"id": "example-1.4.0", "scope": "cell", "kind": "one-way"}]}
```

- `version` is the highest entry version at or below the running release. `entries` holds every entry at that version, so two entries at one version need no tie rule.
- `observed` with a null `version` and no entries means that no entry lies at or below the running release.
- `unknown` with a null `version` means that the copy is missing or invalid, or the running version does not parse.

Versions compare as numeric `MAJOR.MINOR.PATCH`, the pattern that the barrier schema fixes. `cellctl` has the same parse (`infra/cellctl/src/cellctl/barriers.py:20-38`), but the cell does not install `cellctl`.

The report covers the entries that the running release's own file lists. An entry added later for an older version does not appear on a cell that runs that older release.

Rejected: mounting the file into the cell. A local cell has no mount, and a mount can come from another release than the image.

### D11. Each operation has a fixed bound

| Operation | Work per call |
|---|---|
| `notes.read` | One page read, one history page of at most 50 entries, and two index seeks for at most six intake rows. |
| `notes.create` | One note through one semantic creation batch. The note's text is at most 262,144 bytes. |
| `notes.supersede` | One new note and one predecessor update in one batch. The same text bound. |
| `notes.set_status` | One frontmatter edit of one page. |
| Discovery | One read of the barrier copy at composition. No read per request. |

A text over the bound refuses with `CONTENT_TOO_LARGE` before any other check runs. Discovery publishes the bounds as the limits `guarded_note_text_bytes` and `guarded_note_history_page`.

Rejected: no text bound. A service caller retries in a loop, and nothing else bounds the cost of one create.

## Risks / Trade-offs

- [A caller that skips the preview cannot commit] → The commit refuses with `INVALID_DRAFT_TOKEN`, which names the missing fields. A write costs two calls, and the second carries the replay.
- [A busy cell refuses more often than an agent write] → An agent write can queue; a service write refuses. The caller already retries with its key.
- [`pending_writes` reads `incomplete` while old rows lack keys] → Rows queued before this change have no key until they settle. The state says so, and the caller treats the note as uncertain.
- [The text bound refuses a long note] → The bound is a limit in discovery, so a caller can check before it sends.

## Migration Plan

1. Ship the operations, the target key on queued rows and the indexes in one release. The indexes build at store open, as the kept indexes do.
2. A service caller requires `guarded_notes` in discovery before it calls the operations. A release without it advertises nothing, so the caller does not call.
3. To roll back, the caller stops calling the operations. Nothing in the vault depends on them.

The change needs no upgrade barrier entry. An earlier release ignores the new indexes and the target key on queued rows, so a rollback works.

## Open Questions

None.
