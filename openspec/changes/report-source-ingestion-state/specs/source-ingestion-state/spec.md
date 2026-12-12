## ADDED Requirements

### Requirement: Each Source has an enrichment record

Each Source SHALL have one enrichment entry for each enrichment kind that applies to it. Each entry SHALL carry a state from the closed set `present`, `pending`, `failed`, `refused` and `unavailable`, a reason, a next action and its acquisition provenance.

#### Scenario: A link-only video
- **WHEN** an agent reads the state of a Source that a link-only save filed for a video page
- **THEN** the `original` entry is `unavailable` with the reason "link only: the item itself is not held"

#### Scenario: A transcript without the recording
- **WHEN** a Source holds a transcript and no recording
- **THEN** its `transcript` entry is `present`, and its `original` and `audio` entries are `unavailable`
- **AND** the reply's first line says that the recording is not held

### Requirement: Completion counts the original and what this connection can produce

A reply SHALL set `complete: true` only when every applicable required kind, and every applicable optional kind that this connection can produce, is `present`. The `enrichments` pack SHALL mark `original` as required, so a link-only or transcript-only Source SHALL read `complete: false`. A reply SHALL set `settled: true` only when no entry is `pending`. The reply's first line SHALL name each entry that is not `present`.

#### Scenario: A fully processed upload
- **WHEN** every applicable entry of an uploaded video is `present`
- **THEN** the reply sets `complete: true` and `settled: true`

#### Scenario: A link-only Source is never complete
- **WHEN** a link-only video Source holds every kind that this connection can produce for a link, and nothing is pending
- **THEN** the reply sets `complete: false` and `settled: true`
- **AND** its first line says that the recording is not held

#### Scenario: A transcript-only Source is never complete
- **WHEN** a Source holds a transcript and no recording, and nothing is pending
- **THEN** the reply sets `complete: false` and `settled: true`

#### Scenario: An optional kind this connection cannot produce
- **WHEN** an upload holds its original and every applicable kind except `diarization`, and this deployment runs no speaker engine
- **THEN** the reply sets `complete: true`, and its first line names `diarization` as `unavailable`

#### Scenario: Transcription still queued
- **WHEN** a recording's speech job is queued
- **THEN** the reply sets `complete: false` and `settled: false`

### Requirement: Enrichment kinds are registry data

The enrichment kinds SHALL live in the `enrichments` vocabulary pack. A kind SHALL apply to a Source when its `applies_to` names the Source's extraction kind, or names `link` and the Source holds no original, or when the save's `wants` named it. Code SHALL branch only on an entry's `reader`, `required` and `per_file_choice` values, which the registry schema declares as closed sets, and never on an entry key.

#### Scenario: A vault relabels a kind
- **WHEN** a vault overlay changes the label of the `keyframes` entry
- **THEN** reads show the new label, and code finds the entry through its `reader` as before

#### Scenario: A vault adds a reader
- **WHEN** a vault overlay adds an entry whose `reader` code does not implement
- **THEN** the registry refuses the entry and names the field

### Requirement: Stored states come from filing

`present` SHALL come from the derivative filed with the Source, found through the entry's `reader`. `refused` and `unavailable` SHALL come from the provenance written at filing.

#### Scenario: A fetch refused by a reservation
- **WHEN** a fetch met a TDMRep reservation and kept only the link
- **THEN** the `original` entry reads `refused` and its reason names the reservation

### Requirement: Live states come from the Source's own records

`pending` and `failed` SHALL come from the Source's own job and upload records. A queued or running job SHALL read `pending`, and its reason SHALL say which. A failed job SHALL read `failed`, and its next action SHALL name the retry call.

#### Scenario: Transcription is queued
- **WHEN** a recording's speech job is queued
- **THEN** its `transcript` entry is `pending` and its reason says "queued"

#### Scenario: A job failed
- **WHEN** a recording's speech job failed
- **THEN** its `transcript` entry is `failed` and its next action names the retry call

### Requirement: Every blocked reason maps to a state

A blocked job SHALL map by its typed blocked reason. `memory_blocked` SHALL read `pending`. `engine_disabled`, `engine_unavailable`, `hydration_too_large` and `over_budget` SHALL read `unavailable`. `child_crashed` SHALL read `failed`. Each entry SHALL carry the reason and its next action. A NULL reason SHALL read `unknown` with "blocked; reason not recorded". Any other stored reason SHALL read `unknown` with the stored value.

#### Scenario: An engine is off
- **WHEN** a recording's speech job is blocked because the deployment switched the speech engine off
- **THEN** its `transcript` entry is `unavailable` and its reason names the engine

#### Scenario: Waiting for memory
- **WHEN** a recording's speech job is blocked on memory
- **THEN** its `transcript` entry is `pending` with the reason "waiting for memory"

#### Scenario: Over this deployment's processing budget
- **WHEN** a recording's speech job is blocked as `over_budget`
- **THEN** its `transcript` entry is `unavailable` with the reason "the file exceeds this deployment's processing budget", and its reason says that the job returns when the budget rises

#### Scenario: A blocked job with no recorded reason
- **WHEN** a recording's speech job is blocked and its blocked reason is NULL
- **THEN** its `transcript` entry reads `unknown` with the reason "blocked; reason not recorded"

#### Scenario: A reason from a newer release
- **WHEN** a job carries a blocked reason that this release does not know
- **THEN** its entry reads `unknown` and shows the stored reason

### Requirement: An unreadable record answers unknown

When the Source's job or upload records cannot be read, the reply SHALL answer `state: unknown` with the reason. It SHALL report no entry from a guess.

#### Scenario: The job store cannot be read
- **WHEN** the Source's job records cannot be read
- **THEN** the reply answers `state: unknown` with the reason, and no entry reads `present` or `unavailable` from a guess

### Requirement: Filing writes provenance onto the Source

Filing SHALL write an `acquisition` block into the Source's frontmatter. The block SHALL hold the route, the UTC filing time, the actor's kind, the client name when known, the legal-basis label, the opt-out results and the acquisition request: the caller's address, reason and `wants`. When a `link-providers` row limited the fetch, the block SHALL also hold the row key and its reason. A correction SHALL NOT rewrite the block.

#### Scenario: A fetched page records how it was acquired
- **WHEN** a Cloud cell files a page through a `save_source(title, url)` fetch
- **THEN** the Source's `acquisition` block names the route `page-capture`, the filing time, the actor, the label `tdm-temporary`, the opt-out results and the request

#### Scenario: Provenance outlives the acquisition record
- **WHEN** an agent reads a fetched Source 40 days after the fetch
- **THEN** the reply still reports the route, the time, the actor and the label

### Requirement: Every stored hash or signature names its algorithm

Every hash or signature that provenance or a receipt stores SHALL carry its algorithm identifier, such as `sha256` or `hmac-sha256`. A reader SHALL NOT infer the algorithm from a value's length.

#### Scenario: A receipt's digest
- **WHEN** an agent reads a deletion receipt
- **THEN** its digest carries the identifier `hmac-sha256` beside the value

### Requirement: Each enrichment records its own provenance

A derivative that lands after filing SHALL add its own provenance entry with its route, time and actor, such as the publisher's captions or the service's speech recognition. A Source filed before this change SHALL report its provenance as "not recorded".

#### Scenario: Captions arrive
- **WHEN** the publisher's caption track becomes a Source's transcript
- **THEN** the `transcript` entry's provenance names the caption route and its time

#### Scenario: An old Source
- **WHEN** an agent reads a Source filed before this change
- **THEN** its entries come from its derivatives, and its provenance reads "not recorded: filed before provenance was kept"

### Requirement: sources.by_url reads the state of one Source

`inspect_memory(operation="sources.by_url")` SHALL take at most one of `url` and `source`. With `source`, the reply SHALL carry that one Source's full enrichment record, with live states. With `url`, each listed Source SHALL carry its stored record and the `source` call that reads its live states. The operation SHALL add no public tool, and SHALL refuse both arguments together.

#### Scenario: An agent reads one Source's state
- **WHEN** an agent calls `sources.by_url` with a Source ref as `source`
- **THEN** the reply carries every applicable entry with its state, reason and next action

#### Scenario: An agent checks an address
- **WHEN** an agent calls `sources.by_url` with a `url` that two Sources hold
- **THEN** each listed Source carries its stored record and the call that reads its live states

#### Scenario: Both arguments
- **WHEN** an agent calls `sources.by_url` with `url` and `source`
- **THEN** the service refuses and tells the agent to give one of them or neither

### Requirement: sources.by_url with no argument lists the connection's capabilities

`sources.by_url` with neither argument SHALL return the connection-wide capability listing. It SHALL list every `link-providers` row's verdict in this column, the engines that are on, the kinds each extraction kind can produce, the kinds that `wants` may queue, and each `provider-integrations` row with its directions and its state in this column. It SHALL read no vault content. No other read SHALL list provider rows.

#### Scenario: An agent asks what this connection can do
- **WHEN** an agent calls `sources.by_url` with no argument on a personal server
- **THEN** the reply lists the link routes, the engines, the producible kinds and the provider rows that are on in the `personal` column

### Requirement: A state read covers one Source and scans nothing

A `source` read SHALL read one Source's frontmatter, its derivatives through the entries' readers, and its own job and upload records by key. A `url` read SHALL read only the stored records of the Sources it lists, at most five. No state read SHALL scan the vault, the job store or the upload store.

#### Scenario: A large vault
- **WHEN** an agent reads one Source's state in a vault of any size
- **THEN** the read touches only that Source's own records, and its cost does not grow with the vault

### Requirement: Every sources.by_url reply carries the connection's capabilities

Every `sources.by_url` reply SHALL carry a `connection` block. For an address with a host row, the block SHALL give that row's route for this deployment, with its reason. For any other address, it SHALL say that the route depends on the response type and give the outcome for each content-type row and the fallback. Each outcome SHALL list the kinds this connection can produce. The block SHALL read only pack rows and engine state.

#### Scenario: A video platform link before the save
- **WHEN** an agent calls `sources.by_url` for a video page whose row is link-only in every column
- **THEN** the `connection` block says `link-only` with the row's reason, before any save

#### Scenario: An address whose route depends on the response
- **WHEN** an agent calls `sources.by_url` for an address on a host with no host row
- **THEN** the block says "depends on the response type" and gives the route and kinds for a page, an audio file and any other type

#### Scenario: A connection without speech recognition
- **WHEN** an agent calls `sources.by_url` for a podcast episode on a deployment whose speech engine is off
- **THEN** the `connection` block lists no `transcript` among the kinds it produces

### Requirement: save_source queues wanted kinds only where the deployment allows

`save_source` SHALL take an optional `wants` list of enrichment kinds. It SHALL queue a kind only when its engine is installed and on, and the deployment's `on_request` setting lists the kind. The setting SHALL ship empty. The reply SHALL say for each kind whether it will be produced, is queued or is present, or why it cannot be queued. Filing SHALL record the requested kinds.

#### Scenario: Frames for a link-only video
- **WHEN** an agent calls `save_source(title, url, wants=["transcript", "keyframes"])` for a link-only video page
- **THEN** the reply says that neither can be queued, because the connection keeps only the link
- **AND** a later state read lists both kinds as `unavailable`

#### Scenario: A kind the deployment allows on request
- **WHEN** an agent sends `wants=["keyframes"]` for an uploaded video on a deployment that samples no scene frames by default, its frame engine is on, and `on_request` lists `keyframes`
- **THEN** the reply says `queued`, and a scene-frame job for that Source is queued

#### Scenario: A kind the deployment does not allow
- **WHEN** an agent sends `wants=["keyframes"]` for that video on a deployment whose `on_request` setting is empty
- **THEN** the reply says that the kind cannot be queued, because the deployment does not allow it on request

### Requirement: A wanted kind with a per-file choice uses that choice

A kind whose `per_file_choice` names an existing intake choice SHALL be requested through that choice, never through `on_request`. `wants=["diarization"]` SHALL set `diarize` to true on each file handle that carries no explicit choice; that choice overrides the deployment default. A call in which any handle sends `diarize: false` SHALL be refused, naming the conflict. A call with no file handle SHALL say that no choice was set.

#### Scenario: Speaker labels through wants
- **WHEN** an agent sends `wants=["diarization"]` for an uploaded recording on a deployment whose default skips speaker labels and whose `on_request` setting is empty
- **THEN** the item's `diarize` choice is stored as true, and the reply says `queued`

#### Scenario: A conflicting choice
- **WHEN** an agent sends `wants=["diarization"]` with a file handle that says `diarize: false`
- **THEN** the service refuses the call and names the conflict

#### Scenario: Speaker labels for a supplied transcript

- **WHEN** an agent sends `wants=["diarization"]` with a file handle that also supplies its transcript
- **THEN** the reply says that speaker labels are refused for a supplied transcript, as the automatic-media-processing spec says, and sets no choice

### Requirement: wants never changes route or policy

A `wants` entry SHALL NOT change the route, a policy or a deployment setting. An unknown kind SHALL be refused with the list of known kinds. `wants` SHALL NOT stop a call from being a fetch request.

#### Scenario: An unknown kind
- **WHEN** an agent sends `wants=["subtitles-hd"]`
- **THEN** the service refuses and lists the known kinds

### Requirement: save_source takes agent-supplied metadata

`save_source` SHALL take an optional top-level `metadata` object with the closed keys `creator` (at most 200 characters), `published` (an ISO 8601 date at day, month or year precision) and `description` (at most 5,000 characters). It SHALL refuse any other key and any malformed value, and name the fix. `metadata` SHALL NOT stop a call from being a fetch request.

#### Scenario: A malformed date
- **WHEN** an agent sends `metadata={"published": "last spring"}`
- **THEN** the service refuses and names the ISO 8601 format

#### Scenario: Metadata on a fetch
- **WHEN** an agent calls `save_source(title, url, metadata={...})` with no content, files or options
- **THEN** the service treats the call as a fetch request

### Requirement: Supplied metadata is labelled on every read

The Source SHALL store `metadata` under `supplied_metadata`, with `supplied_by` set to the actor's kind. It SHALL mark a caller-supplied `title` the same way. Every read SHALL label these fields as supplied by the agent or the person. The service SHALL NOT present them as read from the item.

#### Scenario: A link-only save with metadata
- **WHEN** an agent saves a video link with `metadata={"creator": "Example Channel", "published": "2024-05"}`
- **THEN** the Source keeps both fields under `supplied_metadata` with `supplied_by: agent`
- **AND** a state read says "link only; the agent supplied the metadata"
