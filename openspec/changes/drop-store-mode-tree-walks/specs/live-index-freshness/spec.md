## ADDED Requirements

### Requirement: The store sweep traverses the vault once with the shared entry rule

A store-mode sweep SHALL traverse the vault once per run, list each folder at most once, and yield the owned files and the unowned files whose rows it checks. It SHALL NOT stat a stored page's projected file outside the owned pass. Its report SHALL give the traversal's wall time and process CPU beside hashing and import, and count the unowned files found with no row and no queued refresh intent.

#### Scenario: One traversal yields the sets of today's walks

- **WHEN** a sweep runs on a vault with dot-named folders, conflict copies, reserved families and collection layers
- **THEN** the sweep lists each folder of the vault at most once
- **AND** its owned set equals the owned walk's set, and its row-check set equals today's walks' set

#### Scenario: The report attributes the traversal

- **WHEN** a sweep completes
- **THEN** its report gives the wall time and process CPU of the traversal, the hashing and the import, and its count of missed events

### Requirement: The importer keeps rows only for files the shared entry rule admits

The sweep's traversal and the importer's judgement of an event SHALL treat an unowned file as present only when the shared walker's entry rule admits it.

#### Scenario: Linked unowned files lose their rows

- **WHEN** a sweep or an event meets a symlinked or hard-linked unowned Markdown file
- **THEN** the importer keeps no lexical or identity row for it

### Requirement: Store status says how reads were served

Store status SHALL describe the process that answers it. It SHALL show whether that process's store-mode reads serve the unowned files below owned folders from rows or walk for them, the time since which the watcher has been live, the time of the last full unowned sweep, and the last sweep's count of missed events with that sweep's time. Each value SHALL show as unknown before its first measurement, never as 0.

#### Scenario: Status before the first sweep

- **WHEN** store status runs before any sweep has completed
- **THEN** it shows the sweep time and the missed-event count as unknown

#### Scenario: Status without a live watcher

- **WHEN** store status runs in a process without a live watcher
- **THEN** it shows that reads walk, and gives no watcher time
