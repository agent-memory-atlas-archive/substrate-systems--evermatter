## ADDED Requirements

### Requirement: The store sweep traverses the vault once with the shared entry rule

A store-mode sweep SHALL traverse the vault once per run, list each folder at most once, and yield the owned files and the unowned files whose rows it checks. It SHALL NOT stat a stored page's projected file outside the owned pass. Its report SHALL give the traversal's wall time and process CPU beside hashing and import, and its count of missed events. Its unowned set SHALL be what the shared entry rule admits, with no recall-policy filter.

#### Scenario: One traversal yields the sets of today's walks

- **WHEN** a sweep runs on a vault with dot-named folders, conflict copies, reserved families and collection layers
- **THEN** the sweep lists each folder of the vault at most once
- **AND** its owned set equals the owned walk's set, and its row-check set equals today's walks' set without their recall-policy filter, less symlinked and hard-linked files

#### Scenario: The report attributes the traversal

- **WHEN** a sweep completes
- **THEN** its report gives the wall time and process CPU of the traversal, the hashing and the import, its count of missed events, and whether it read every folder

### Requirement: The sweep counts the watcher's missed events

A missed event SHALL be an unowned Markdown file below a dot-named entry of an owned folder, other than the managed root, that the sweep listed with no presence row. The sweep SHALL read the presence rows after its traversal and SHALL NOT count a file that it listed less than one watcher latency before that read. A sweep that read every folder is a whole sweep.

#### Scenario: Files without lexical rows are not missed events

- **WHEN** two sweeps run over a vault whose dot-named folders below owned folders hold a non-UTF-8 file and a file that access policy keeps out of the index
- **THEN** neither sweep counts either file as a missed event

### Requirement: The importer records the presence of every unowned file below an owned folder

The importer SHALL record a presence row for each unowned Markdown path below a dot-named entry of an owned folder, other than the managed root, whose file an `lstat` shows as a regular file, whatever its bytes, in the commit that queues its refresh. It SHALL remove the row only when the file is gone or is no longer a regular file, or when a whole sweep did not list the path. A read failure SHALL NOT remove a presence row.

#### Scenario: A file that becomes unreadable keeps its presence

- **WHEN** a recorded dot-named Markdown file below an owned folder becomes unreadable
- **THEN** its presence row stays, and the next corpus read lists it

#### Scenario: A case-variant row leaves at the next sweep

- **WHEN** rows hold a path whose folder a person renamed by letter case, and the sweep reads every folder
- **THEN** the sweep removes that path's presence, lexical and identity rows without reading the path
- **AND** the sweep records a complete unowned sweep

### Requirement: The importer keeps lexical and identity rows only for files the shared entry rule admits

The sweep's traversal and the importer's judgement of an event SHALL keep lexical and identity rows for an unowned file only when the shared walker's entry rule admits it. A hard-linked file below an owned folder SHALL keep its presence row.

#### Scenario: Linked unowned files lose their rows

- **WHEN** a sweep or an event meets a symlinked or hard-linked unowned Markdown file
- **THEN** the importer keeps no lexical or identity row for it

### Requirement: The serving process records how it reads

The serving process SHALL write its read state to `store_meta` when its watcher becomes live or stops being live, and after each whole sweep. A status command SHALL NOT report its own process's walk as the vault's read state.

#### Scenario: A watcher that stops being live updates the record

- **WHEN** the serving process's watcher stops being live
- **THEN** its read-state record says that its reads walk, with the time it wrote the record

### Requirement: Store status says how the serving process reads

Store status SHALL show the serving process's read-state record, from any process: whether its reads serve the unowned files below owned folders from presence rows or walk, the time since which its watcher has been live, its last whole sweep's missed-event count with that sweep's time, the record's as-of time, and the time of the last full unowned sweep. Each value SHALL show as unknown before its first measurement, never as 0.

#### Scenario: Status before the first sweep

- **WHEN** store status runs before any sweep has completed
- **THEN** it shows the sweep time and the missed-event count as unknown

#### Scenario: Status from the CLI names the serving process

- **WHEN** a CLI process runs store status while the service's watcher is live
- **THEN** it shows that the service's reads serve the class from presence rows, with the record's as-of time
- **AND** it states that the CLI's own reads walk

#### Scenario: Status when no serving process has written a record

- **WHEN** store status runs and no process has written a read-state record
- **THEN** it shows the serving process's read state as unknown
