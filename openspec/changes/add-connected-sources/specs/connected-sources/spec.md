## ADDED Requirements

### Requirement: Providers are rows of a shipped registry

The service SHALL read its connected providers from the shipped pack `connected-sources`. Each row SHALL have a `role` of `source` or `destination`, a `credential` of `none`, an HTTPS URL template on one host, and a state of `on` or `off` for each deployment column `personal`, `hosted` and `business`. The service SHALL refuse a malformed row when the pack loads. A vault overlay SHALL change no row.

#### Scenario: A malformed row
- **WHEN** a row names an `http://` URL or a `role` that is neither `source` nor `destination`
- **THEN** loading the pack fails and names the row and the attribute to fix

#### Scenario: A vault overlay names a provider
- **WHEN** a vault holds `_Schema/connected-sources.yaml` with a row
- **THEN** the service ignores the overlay and serves the shipped rows only

### Requirement: A row declares its role's shape

A source row SHALL name its cursor field and unit, cursor parameter, page size, overlap, request interval, page cap, collection template and import mapping. A destination row SHALL name its request fields, item limit, request interval and the answer fields that hold the link and its expiry. Code SHALL branch on the closed attributes `role`, `credential`, cursor unit and deployment state, and never on a provider's key.

#### Scenario: A source row without a cursor
- **WHEN** a source row omits its cursor field
- **THEN** loading the pack fails and names the missing attribute

### Requirement: Cloud needs an ownership proof first

The pack loader SHALL refuse a source row with `credential: none` that is `on` in the `hosted` or `business` column, because a Cloud cell must prove that the account belongs to the caller.

#### Scenario: A source row is on for Cloud
- **WHEN** a source row with `credential: none` is `on` in the `hosted` column
- **THEN** loading the pack fails

### Requirement: A provider that is off here answers so

`refresh_source` and `deliver_list` SHALL take the deployment column from the link acquisition deployment setting. A row that is `off` in that column, or whose host that setting turns off, SHALL refuse with `CONNECTED_SOURCE_OFF` and say that the provider is not available on this service. The call SHALL fetch nothing and write nothing.

#### Scenario: A Cloud cell is asked to refresh
- **WHEN** an agent calls `refresh_source` for ListenBrainz on a Cloud cell
- **THEN** the call refuses with `CONNECTED_SOURCE_OFF` and makes no request

#### Scenario: An unknown provider
- **WHEN** an agent names a provider that no row has, or a destination as a source
- **THEN** the call refuses with `CONNECTED_SOURCE_UNKNOWN` and lists the providers of the right role

### Requirement: The first refresh connects a collection

`refresh_source` SHALL take `connection: {provider, account?}` and an optional `collection`. When no collection holds a saved import named after the provider, the call SHALL need `account`. It SHALL connect the collection that `collection` names, else the collection with the row's template title, else a new collection from the template. The connected collection SHALL hold `imports.<provider>` with the row's format, mapping and `connection: {provider, account}`.

#### Scenario: The first call creates the collection
- **WHEN** a vault has no plays collection and an agent calls `refresh_source` with `{provider: listenbrainz, account: <name>}`
- **THEN** the service creates the collection from the row's template, saves the import with its connection, and imports the fetched listens

#### Scenario: An existing collection is adopted
- **WHEN** a collection with the template's title and every mapped field already exists
- **THEN** the service adds the saved import to that collection and imports into it, without a new collection

### Requirement: Connecting follows the capture setting

A new collection and a manifest revision SHALL follow the vault's capture setting, as `record_memory` create and revise do. When the setting refuses, the call SHALL answer with the drafted call and write no row. A collection that lacks a mapped field SHALL refuse with the fields it lacks.

#### Scenario: The capture setting refuses a new collection
- **WHEN** the capture setting refuses automatic creation
- **THEN** the reply carries the drafted create call and no collection or row is written

### Requirement: A connected collection keeps its account

A later call SHALL find the collection by its saved import and SHALL need no `account`. A call whose `account` differs from the connected account SHALL refuse with `CONNECTED_SOURCE_ACCOUNT_CHANGED`, fetch nothing, and name the revise that changes the connection.

#### Scenario: A later call without an account
- **WHEN** a collection holds the saved import for ListenBrainz and an agent calls `refresh_source` with `{provider: listenbrainz}`
- **THEN** the service refreshes that collection for the connected account

#### Scenario: A different account
- **WHEN** an agent calls `refresh_source` with an account that differs from the connected one
- **THEN** the call refuses with `CONNECTED_SOURCE_ACCOUNT_CHANGED` and fetches nothing

### Requirement: A refresh fetches forward from the stored cursor

A refresh SHALL read the largest stored value of the row's cursor field and subtract the row's overlap, or start from the newest page when the collection is empty. It SHALL request pages in ascending cursor order. After a page, the next bound SHALL be the page's newest cursor value minus one unit, so that items that share that value are fetched again. The refresh SHALL keep no stored window: each call starts from the stored cursor.

#### Scenario: Listens that share a second across a page boundary
- **WHEN** the 1,000th item of a page and the first items after it share one `listened_at`
- **THEN** the next page starts one second earlier, and every item is imported once

#### Scenario: A late listen inside the overlap
- **WHEN** a listen arrives at the provider with a `listened_at` within the overlap before the stored cursor
- **THEN** the next refresh imports it

### Requirement: A refresh stops at a bound

A refresh SHALL stop at a page shorter than the page size, at the row's page cap, or when the call's time budget ends, and SHALL wait at least the row's interval between requests. A full page whose items all share one cursor value SHALL stop paging with `CONNECTED_SOURCE_PAGE_STUCK`.

#### Scenario: A refresh stops at the page cap
- **WHEN** more pages are newer than the cursor than the page cap allows
- **THEN** the reply says `more_available`, and the next call continues from the new stored cursor with no gap

#### Scenario: A full page within one second
- **WHEN** a full page holds items that all share one cursor value
- **THEN** the refresh stops paging and reports `CONNECTED_SOURCE_PAGE_STUCK` with the value

### Requirement: A refresh keeps the provider's answer

When at least one fetched item is not stored yet, a refresh SHALL preserve the raw page answers, byte for byte, inside one JSON document `{"pages": [...]}`, as one Evidence file whose name is unique to the provider, the account and the UTC time. It SHALL then start one import of that file through the saved import, with invalid rows skipped and counted.

#### Scenario: The answer is kept
- **WHEN** a refresh imports new listens
- **THEN** the Evidence file holds the provider's page answers as received, and each imported row lists that file as its source

### Requirement: A refresh writes nothing when nothing is new

When every fetched item is already stored, the refresh SHALL preserve nothing, import nothing and answer `up_to_date`. A refresh SHALL wait a bounded time for the import it started. When that import is still running, the refresh SHALL answer `importing` with the import's continuation, which the import's status mode reads.

#### Scenario: Nothing is new
- **WHEN** an agent refreshes twice and no listen arrived between the calls
- **THEN** the second reply is `up_to_date`, and no Evidence file or import is added

#### Scenario: An import is still running
- **WHEN** the refresh's own import has not finished within the wait
- **THEN** the reply is `importing` and carries the continuation that reads the import's progress

### Requirement: A refresh reaches only the provider's documented address

The service SHALL build each request from the row's URL template, with the account percent-encoded with no safe characters. It SHALL refuse a built URL whose host or path prefix differs from the template's. It SHALL follow no redirect, send the Evermatter `User-Agent`, and read at most a fixed number of bytes per answer. It SHALL NOT read `robots.txt`, because the row is the policy for a documented API.

#### Scenario: An account that tries to change the path
- **WHEN** an agent passes an account such as `name/../other?count=5`
- **THEN** the request names exactly one encoded path segment, and the provider sees no extra parameter

#### Scenario: A redirect
- **WHEN** the provider answers with a redirect
- **THEN** the refresh stops with `CONNECTED_SOURCE_UNREADABLE` and follows nothing

### Requirement: Every outcome leads with a sentence the agent can repeat

A reply of `refresh_source` or `deliver_list` SHALL lead with an `outcome` and one plain sentence for the person. Error codes, provider status, request counts and import job details SHALL sit in a `diagnostics` part. A refusal SHALL name what to change. The outcomes of `refresh_source` SHALL be `refreshed`, `importing`, `up_to_date` and the refusals.

#### Scenario: A mistyped account
- **WHEN** an agent connects an account that the provider does not know
- **THEN** the reply refuses with `CONNECTED_SOURCE_ACCOUNT_NOT_FOUND`, asks the person to check the name, and nothing is written

### Requirement: A rate limit keeps what was fetched

A 429 SHALL stop paging. The reply SHALL keep the pages already fetched, start their import, and say how many seconds to wait before the next call.

#### Scenario: The provider limits the rate
- **WHEN** the provider answers 429 after two pages
- **THEN** the reply imports the two pages and says how many seconds to wait

### Requirement: A refresh respects the collection's row ceiling

A refresh SHALL refuse with `COLLECTION_ITEM_LIMIT` and its next step when the collection's room under the store's row ceiling is smaller than the items the refresh would add.

#### Scenario: The collection is full
- **WHEN** the collection holds 100,000 rows and a refresh finds new listens
- **THEN** the refresh refuses with `COLLECTION_ITEM_LIMIT` and adds nothing

### Requirement: deliver_list hands a tracklist to a destination

`deliver_list` SHALL take `connection: {provider, destination?, description?}`, a `title` and `rows`, each row a track with `title` and optional `artists`, `album` and `isrc`. It SHALL refuse more rows than the item limit, and a row without a title, before any request. It SHALL send one request and answer `delivered` with the import link and its expiry as an ISO 8601 UTC time. It SHALL write nothing to the vault.

#### Scenario: A tracklist reaches Soundiiz
- **WHEN** an agent calls `deliver_list` with a title and 26 tracks for Soundiiz
- **THEN** the reply carries the import link and the time it expires, and the vault is unchanged

#### Scenario: Too many tracks
- **WHEN** an agent sends 250 tracks to a destination whose limit is 200
- **THEN** the call refuses before any request and says to split the list into lists of at most 200

### Requirement: deliver_list names each provider refusal

A 429 SHALL answer `retry_later` with the provider's wait. A 400 SHALL refuse and say that the list or the destination name was not accepted. A 503 SHALL answer `failed` and say to try again.

#### Scenario: An unknown destination name
- **WHEN** the destination answers 400 for a destination name
- **THEN** the reply refuses and asks for a valid destination name, or none to let the person choose

### Requirement: An import time basis reads unix time

An import time basis SHALL accept `unix: seconds` or `unix: milliseconds` with an `instant` base and no zone, offset, floating flag or increment. It SHALL read a JSON number as the time since 1970-01-01T00:00:00Z in that unit, and give the UTC instant with offset `+00:00`. A value that is not a finite number SHALL be refused as `TIME_BASIS_INVALID`. A mapping whose every basis is unix SHALL need no `local_date` target.

#### Scenario: A listen's timestamp
- **WHEN** a mapping declares `time: {from: [{instant: listened_at, unix: seconds}], instant: listened_at}` and a row has `listened_at: 1765695360`
- **THEN** the stored `listened_at` is `2025-12-14T06:56:00Z`

#### Scenario: A unix basis with a zone
- **WHEN** a basis declares `unix` together with `zone`
- **THEN** the mapping is refused at the `unix` key

### Requirement: The actions say what they never do

The contract that the service publishes SHALL state that a refresh never removes a stored row when the provider deletes an item, that a refresh rewrites the mapped fields of rows inside the overlap window, and that `deliver_list` never learns which tracks the destination matched.

#### Scenario: A listen deleted at the provider
- **WHEN** a person deletes a listen at the provider after it was imported
- **THEN** the stored row stays, and the contract says so
