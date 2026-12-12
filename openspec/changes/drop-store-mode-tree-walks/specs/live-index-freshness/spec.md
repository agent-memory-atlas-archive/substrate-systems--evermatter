## ADDED Requirements

### Requirement: The importer keeps an inventory of unowned files

In store mode, the importer SHALL keep an inventory of the Markdown files that the store does not own and that a per-call corpus walk would reach. The inventory SHALL hold no canonical data, and writing it SHALL NOT move the store revision. The event import SHALL add, update or remove the row of each unowned path that an event names.

#### Scenario: An event updates the inventory

- **WHEN** the watcher reports that an unowned Markdown file was created, changed or deleted
- **THEN** the importer adds, updates or removes that file's inventory row

### Requirement: Only a whole sweep replaces the unowned inventory

A store-mode sweep SHALL replace the unowned inventory from its traversal only when the traversal was whole and judged every unowned file. Its record of the last complete sweep SHALL hold the reconcile interval that the watcher ran it under. A sweep that could not read a folder or left an unowned file unjudged SHALL leave the previous inventory and record in place.

#### Scenario: A partial sweep keeps the last complete inventory

- **WHEN** a sweep cannot read a folder or leaves an unowned file unjudged
- **THEN** the inventory and the record of the last complete sweep stay as they were

### Requirement: The store sweep walks the tree once and reports its cost

A store-mode sweep SHALL walk the vault tree once per run. That traversal SHALL yield the owned files that the owned walk yields, the unowned inventory, and the unowned files whose rows the sweep checks, each equal to what today's separate walks yield. It SHALL NOT stat the projected file of a stored page outside the owned pass. The sweep report SHALL give the wall time and process CPU of the traversal, the hashing, the unowned checks and the import.

#### Scenario: One traversal yields the sets of today's walks

- **WHEN** a sweep runs on a vault with dot folders, skip folders, conflict copies, symlinks, hard links and collection layers
- **THEN** the sweep lists each directory of the vault at most once
- **AND** its owned, inventory and row-check sets equal the sets of today's walks

#### Scenario: The report attributes the sweep

- **WHEN** a sweep completes
- **THEN** its report gives the wall time and process CPU of the traversal, the hashing, the unowned checks and the import
