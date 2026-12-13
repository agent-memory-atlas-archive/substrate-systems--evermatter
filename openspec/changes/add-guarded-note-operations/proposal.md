## Why

A service caller keeps its own record of notes it wrote in a vault. It must read a note, then change that note only if nobody changed it since the read. It must also retry a write after a lost reply without making a second note. No service operation does this today.

- `remember`, `edit_memory` and `replace_memory` declare no service feature, so discovery does not advertise them (`cell_identity.py:45-59`). The service operations today serve Sources and passages only (`commands.py:18207-18225, 18374-18387`).
- `replace_memory` takes no predecessor content hash. It reads the predecessor at call time (`replace.py:585`), so a caller cannot bind a supersede to the version it read.
- The typed `supersede_note` fills its own draft fields, so a resent supersede is a new draft. A replay of a landed supersede can refuse with `ALREADY_SUPERSEDED` (`replace.py:604-625`).
- A replayed create refuses with `DRAFT_ALREADY_COMMITTED` (`relation_review.py:4045`). Only `replace_memory` turns that refusal into a result (`replace.py:680-688`).
- A caller cannot learn from one read whether another write to the note is still waiting to apply.
- A caller cannot learn which upgrade barrier the running release is past. The barrier file reaches only the platform chart (`infra/helm/platform/files/upgrade-barriers-v1.json`).

## What Changes

- **Four service operations behind one feature.** `notes.read`, `notes.create`, `notes.supersede` and `notes.set_status` are door operations of four service commands. Each runs the existing leaf. Each declares the service feature `guarded_notes`, so discovery lists it.
- **A content hash guard on every change to an existing note.** `notes.supersede` and `notes.set_status` take `expected_hash`, the `content_hash` that `notes.read` returned. A mismatch refuses with `STALE_EDIT`, the code that a guarded edit already uses.
- **Preview, then commit.** `notes.create` and `notes.supersede` take `validate_only`. A preview runs every check of the commit, writes nothing and returns the draft identity. The commit takes that draft identity.
- **Replays return the first result.** A retry with the same idempotency key returns the first result. A create or supersede resent with its committed draft identity returns the note it made, with `already_committed: true`.
- **One read for the whole state.** `notes.read` returns the text, `content_hash`, status, supersession links, one page of revision history and the pending writes that target the note.
- **Service writes never queue and keep nothing.** A busy cell refuses the write. The caller retries with the same key.
- **Read views.** Each of the four operations declares `read_views` and applies the rules of `owner-memory-read-view`.
- **The upgrade barrier in discovery.** The cell package carries a copy of the barrier file. Discovery reports the newest barrier at or below the running release.

Not in this change:

- A listing of many notes in one call. A later change owns it.
- A status transition replay after the idempotency key expires. The caller reads the status first.
- Rendering these operations on the HTTP service profile of `add-service-cell-contract`. A later profile version can add them, because versions change only by addition (that change's D3).
- Any change to the typed tools `create_note`, `supersede_note` and `edit_note`.

## Capabilities

### New Capabilities

- `guarded-note-operations`: the four service operations, their guards, previews, replays, read views and bounds.

### Modified Capabilities

- `cell-service-identity`: discovery reports the newest upgrade barrier at or below the running release.

## Impact

- `commands.py`: four service commands, each a thin leaf over `read_memory_stored`, `op_remember`, `op_replace_memory` or `op_edit_memory`.
- `replace.py`: an optional predecessor `expected_hash`. `note.py`: an exact draft replay returns the note it made.
- `public_surface.py` and `operation_entries.py`: the `notes` area and its four door operations.
- `write_intake.py` and `write_intake_kept.py`: a target key on queued rows, and one bounded lookup of open rows by target.
- `cell_identity.py`: the feature limits and the `upgrade_barrier` field. A package copy of the barrier file, which the barrier test keeps equal to the source.
- `CONTRIBUTING.md`: the barrier section names the package copy.
- Tests: one scenario test per requirement through the MCP door, and a sample for each operation in the read-view differential run.
- No migration of stored data. The intake store gains two partial indexes. Typed tools and agent listings do not change.
