## ADDED Requirements

### Requirement: One service feature serves four note operations

The service SHALL serve four door operations: `notes.read` through `inspect_memory`, and `notes.create`, `notes.supersede` and `notes.set_status` through `manage_memory`. Each SHALL be a service command that no agent listing names. Each SHALL declare the service feature `guarded_notes`, and discovery SHALL list it from those declarations. Each SHALL run the existing leaf for its effect and SHALL NOT write through a second path.

#### Scenario: Discovery advertises the feature

- **WHEN** a client requests discovery from a cell that serves the four operations
- **THEN** the service contract lists `guarded_notes`
- **AND** its limits list `guarded_note_text_bytes` and `guarded_note_history_page`

#### Scenario: An agent listing omits the operations

- **WHEN** an agent lists the tools and the door operations
- **THEN** no listing names `notes.read`, `notes.create`, `notes.supersede` or `notes.set_status`
- **AND** a call to `notes.read` through `inspect_memory` still answers

### Requirement: The guarded read returns the state of one note

`notes.read` SHALL take exactly one of `path` and `unit_ref`. It SHALL return the note's path, ref, frontmatter, body text, `content_hash`, status and lifecycle class, and its `supersedes` and `superseded_by` links. It SHALL return one page of revision history, at most 50 entries, with a continuation for the next page.

#### Scenario: A read for a later supersede

- **WHEN** a caller reads a note with `notes.read`
- **THEN** the reply carries the body text and the `content_hash` of the stored file
- **AND** a `notes.supersede` with that hash as `expected_hash` passes the hash guard

#### Scenario: The history spans more than one page

- **WHEN** a note has more retained revisions than `history_limit`
- **THEN** the reply holds `history_limit` entries and a continuation
- **AND** a read with that continuation returns the next entries

### Requirement: The guarded read lists the pending writes on its note

`notes.read` SHALL return `pending_writes`, the open intake rows whose target is the note. Each item SHALL carry its state, effect kind and acceptance time, and no arguments or login. The list SHALL hold at most five items and SHALL set `more` when other rows exist.

#### Scenario: A queued edit targets the note

- **WHEN** an agent's edit of a note is queued because the cell is busy
- **AND** a caller reads that note with `notes.read`
- **THEN** `pending_writes` lists one `queued` item with the effect `update`
- **AND** the item carries no arguments and no login

### Requirement: The pending list states its own completeness

`pending_writes` SHALL carry a state: `complete`, `incomplete` or `unknown`. It SHALL be `incomplete` when an open `update` or `append` row has no target key. It SHALL be `unknown` when the intake store does not answer in time. An `unknown` list SHALL NOT be presented as empty.

#### Scenario: The intake store stays busy

- **WHEN** the intake store does not answer within the pending-read bound
- **THEN** `pending_writes` has the state `unknown`
- **AND** the rest of the read answers

#### Scenario: A row without a target key

- **WHEN** the intake holds an open `update` row that has no target key
- **THEN** `pending_writes` has the state `incomplete`

### Requirement: Guarded writes refuse a stale content hash

`notes.supersede` and `notes.set_status` SHALL require `expected_hash`, the `content_hash` of the version that the caller read. When the note's current `content_hash` differs, the service SHALL refuse with `STALE_EDIT` and SHALL write nothing. This SHALL hold for a change between the read and the call, and for a change during the write.

#### Scenario: The note changed after the read

- **WHEN** a caller reads a note, another writer edits it, and the caller sends `notes.set_status` with the first hash
- **THEN** the service refuses with `STALE_EDIT`
- **AND** the note keeps the other writer's version

#### Scenario: A supersede on a changed predecessor

- **WHEN** a caller sends `notes.supersede` with an `expected_hash` that the predecessor no longer holds
- **THEN** the service refuses with `STALE_EDIT`
- **AND** no successor note exists

### Requirement: A preview runs the commit's checks and writes nothing

`notes.create` and `notes.supersede` SHALL take `validate_only`. A preview SHALL run every check of the commit: arguments, note type and status, relation review, vocabulary, the read-view write checks and, for a supersede, the hash guard. A preview SHALL write nothing to the vault, the intake store or the idempotency store. It SHALL return the draft identity and the destination path.

#### Scenario: A preview of a create

- **WHEN** a caller sends `notes.create` with `validate_only` set
- **THEN** the reply carries `draft_id`, `draft_hash`, `draft_token` and the destination path
- **AND** the vault holds no new note

#### Scenario: A preview with a stale hash

- **WHEN** a caller previews `notes.supersede` with a stale `expected_hash`
- **THEN** the service refuses with `STALE_EDIT`, as the commit would

#### Scenario: A preview does not take the commit's key

- **WHEN** a caller previews with an idempotency key and then commits with the same key
- **THEN** the commit runs and does not return the preview

### Requirement: A create or supersede commits its previewed draft

A commit of `notes.create` or `notes.supersede` SHALL require the draft identity that its preview returned. A commit without all three draft fields SHALL refuse with `INVALID_DRAFT_TOKEN` before the leaf runs. Neither operation SHALL take `vocabulary_decision`. A note that needs a new vocabulary term SHALL refuse with `VOCABULARY_DECISION_REQUIRED`.

#### Scenario: A commit without its draft identity

- **WHEN** a caller sends `notes.create` without `validate_only` and without `draft_token`
- **THEN** the service refuses with `INVALID_DRAFT_TOKEN`
- **AND** the vault holds no new note

#### Scenario: A create that needs a new term

- **WHEN** a caller previews `notes.create` for a note whose fields need a term that the vocabulary lacks
- **THEN** the service refuses with `VOCABULARY_DECISION_REQUIRED`

### Requirement: A replay returns the first result

A write sent again with the same idempotency key and the same arguments within the key's retention SHALL return the first result. A `notes.create` or `notes.supersede` whose draft identity already committed SHALL return the note that the draft made. The reply SHALL carry `already_committed: true`, its path and its ref. This SHALL hold with any key or none. `notes.supersede` SHALL test the draft identity before the hash guard.

#### Scenario: A create replayed after a lost reply

- **WHEN** a caller's `notes.create` commits and the reply is lost
- **AND** the caller sends the same draft identity again under a new idempotency key
- **THEN** the reply carries `already_committed: true` and the note's path and ref
- **AND** the vault holds one note for that draft

#### Scenario: A supersede replayed after it landed

- **WHEN** a caller's `notes.supersede` commits and the caller resends it with the same draft identity and the old `expected_hash`
- **THEN** the reply carries `already_committed: true` and the successor's path and ref
- **AND** the service does not refuse with `STALE_EDIT` or `ALREADY_SUPERSEDED`

#### Scenario: A status transition replayed with its key

- **WHEN** a caller resends `notes.set_status` with the same key and arguments within the key's retention
- **THEN** the reply equals the first reply

### Requirement: A status transition sets a declared status

`notes.set_status` SHALL take `path`, `expected_hash`, `status` and `why`. It SHALL refuse a status that the note's type does not declare with `INVALID_NOTE`, naming `status`. It SHALL refuse a status of the `superseded` lifecycle class with `INVALID_NOTE`. It SHALL refuse a note that is already superseded with `ALREADY_SUPERSEDED`. A status equal to the current status SHALL write nothing and SHALL return the current `content_hash`.

#### Scenario: A declared status

- **WHEN** a caller sets a note of a type that declares `active` and `draft` from `active` to `draft`
- **THEN** the note's status is `draft`
- **AND** the reply carries the note's new `content_hash`

#### Scenario: A status outside the type's list

- **WHEN** a caller sets a status that the note's type does not declare
- **THEN** the service refuses with `INVALID_NOTE` and names `status`

#### Scenario: A superseded status set directly

- **WHEN** a caller sets a status whose lifecycle class is `superseded`
- **THEN** the service refuses with `INVALID_NOTE`
- **AND** the note does not change

### Requirement: Guarded writes never queue and keep no input

`notes.create`, `notes.supersede` and `notes.set_status` SHALL NOT queue in the write intake and SHALL keep no input for redeem. A busy cell SHALL refuse with `MUTATION_BUSY`. A write whose outcome is unknown SHALL answer `MUTATION_OUTCOME_UNKNOWN`.

#### Scenario: A busy cell

- **WHEN** a caller sends `notes.set_status` while the writer boundary stays busy
- **THEN** the service refuses with `MUTATION_BUSY`
- **AND** the intake store holds no row for the call

### Requirement: Each note operation accepts a read view

Each of the four operations SHALL declare `read_views`, apply the `read-views` rules and have a sample in its differential run. Under a view, `notes.read` SHALL refuse an outside note as a missing note. A write or preview SHALL pass only when the caller could make it without the view and the resulting note lies in the view scope. `pending_writes` SHALL count only rows whose target the view admits.

#### Scenario: A create outside the view scope

- **WHEN** a caller sends `notes.create` under `owner_memory` for a note that the view scope does not select
- **THEN** the service refuses with `READ_VIEW_WRITE_OUTSIDE`
- **AND** the vault holds no new note

#### Scenario: A read of an outside note

- **WHEN** a caller sends `notes.read` under `owner_memory` for a note outside the view
- **THEN** the refusal equals the refusal for a path that does not exist

#### Scenario: A status transition that leaves the view

- **WHEN** a view scope selects notes by status and a caller sets a status that the scope does not select
- **THEN** the service refuses with `READ_VIEW_WRITE_OUTSIDE`

### Requirement: Each note operation has a fixed bound

`notes.read` SHALL read one page, one history page of at most 50 entries and at most six intake rows by index. `notes.create` and `notes.supersede` SHALL refuse a note text over `guarded_note_text_bytes` with `CONTENT_TOO_LARGE` before any other check. The intake lookup SHALL seek an index and SHALL NOT scan the intake table.

#### Scenario: A text over the bound

- **WHEN** a caller previews `notes.create` with a body one byte over `guarded_note_text_bytes`
- **THEN** the service refuses with `CONTENT_TOO_LARGE`

#### Scenario: A large intake backlog

- **WHEN** the intake holds many open rows for other notes
- **THEN** the pending lookup for one note reads only that note's rows through an index
