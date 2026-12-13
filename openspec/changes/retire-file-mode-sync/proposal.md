## Why

`make-vault-store-canonical` makes the collection store the canonical home of a vault's pages in two steps, which its design D15 sets out. Step 1 makes store mode the default. Step 2 retires file mode: Windows passes acceptance, every Cloud cell migrates, and the file-mode sync machinery goes.

The open tasks of that change mixed both steps, so the change could not archive when step 1 ships. This change takes the work of step 2, and the gates of public Stage 2 retrieval that wait beyond step 1.

## What Changes

- Move the tasks of D15 step 2 here from `make-vault-store-canonical`, with their text and evidence: native Windows acceptance (was 6.3, whose evidence lines stay under 6.3 there), the Cloud cell projection decision (was 6.2), Cloud cell migration (was 7.5), Cloud cell backup and restore (was 10.9), the removal of the in-vault collection replica (was 10.13) and the deletion of the file-mode modules (was 8.1).
- Move the gates of public Stage 2 retrieval here: the outcome comparison of unit-level links (was 5.4) and the run of the outcome evaluation before public Stage 2 retrieval ships (the second half of 7.3).
- `make-vault-store-canonical` keeps D15 step 1, its gates and its switch, and archives when they hold.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None yet. Task 1.6 removes the requirements that only describe file-mode sync, and it adds those spec deltas when it is built.

## Impact

- `openspec/changes/make-vault-store-canonical/tasks.md`: each moved task becomes a ticked line that names this change.
- This change starts with no code. Its tasks change the service, the Cloud cells and the specs when they are built.
