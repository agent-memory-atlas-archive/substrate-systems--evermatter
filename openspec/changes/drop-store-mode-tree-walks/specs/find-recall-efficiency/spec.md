## ADDED Requirements

### Requirement: Store-mode corpus reads list unowned files without a tree walk

In store mode, a corpus read SHALL list the Markdown files that the store does not own from the store's unowned inventory, in the request's snapshot. It SHALL NOT list any directory of the vault while that inventory is current. It SHALL keep each inventory row that the caller's path rule admits. For each caller, the listing SHALL equal what the caller's walk lists today, without the files at paths that the store owns. In file mode, a corpus read SHALL walk as it does today.

#### Scenario: A store-mode find lists no directory

- **WHEN** a caller runs find or recall on a store-mode vault whose unowned inventory is current
- **THEN** the request lists no directory of the vault
- **AND** it returns the stored pages and the unowned files that its walk would return

#### Scenario: File mode keeps its walk

- **WHEN** a caller runs find or recall on a file-mode vault
- **THEN** the request walks the tree as it does today
- **AND** its results equal the results before this change

### Requirement: A store-mode corpus read confirms each listed unowned file

A store-mode corpus read SHALL confirm each inventory row that it keeps with one `lstat` and the walk's entry rule. A row whose file is missing, is a symlink or has another hard link SHALL drop out of that read. The number of filesystem calls of one read SHALL grow with the unowned files it lists, not with the vault's tree.

#### Scenario: A deleted unowned file disappears at once

- **WHEN** a person deletes a listed unowned file and no event import or sweep has run since
- **THEN** the next corpus read does not list the file
- **AND** no audit counts it as a link target

#### Scenario: Filesystem calls do not grow with the tree

- **WHEN** the same unowned files sit in a small and in a large store-mode vault
- **THEN** one corpus read makes the same number of filesystem calls in both vaults

### Requirement: A store-mode unowned listing has a stated freshness bound

A store-mode corpus read SHALL list a new unowned file after the importer handles the file's watcher event, or after the next complete sweep when the event was missed. The unowned inventory SHALL count as current only while the importer's record of its last complete sweep exists, holds the reconcile interval that the sweep ran under, and began less than two such intervals ago.

#### Scenario: An outside file appears after its event

- **WHEN** a person creates an unowned Markdown file while the watcher runs
- **THEN** a corpus read lists the file once the importer has handled the event

#### Scenario: A missed event heals at the next sweep

- **WHEN** a person creates an unowned Markdown file and the watcher misses the event
- **THEN** a corpus read lists the file once the next complete sweep has run

### Requirement: A store-mode corpus read walks when its unowned inventory is not current

When the unowned inventory is not current or cannot be read, a store-mode corpus read SHALL walk as it does today. The request's diagnostics SHALL name the listing's source, the inventory or a walk. For a walk they SHALL name one reason from a closed set: no complete sweep, stale sweep, or unreadable inventory. A setting SHALL return every store-mode read to the walk.

#### Scenario: A stale inventory makes the read walk

- **WHEN** the last complete sweep began more than two recorded intervals ago, or none is recorded
- **THEN** the corpus read walks the tree as it does today
- **AND** its diagnostics name a walk and the reason
