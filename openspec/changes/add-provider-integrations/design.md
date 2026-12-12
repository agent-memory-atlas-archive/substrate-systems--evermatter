# Design

## Context

- Collections already hold lists and histories. In `structured-collections`:
  - "Imports read export members and nested JSON documents" binds each member's SHA-256, checkpoints by member and row, and skips a member imported before.
  - "Derived import collections rebuild from their sources" makes a summary-mode collection take rows only from imports. It refuses row tools with `COLLECTION_DERIVED`, and rebuilds rows from the preserved members its import log names.
  - "A stopped import reverts only its open member" bounds a crash to one member.
  - "Idempotent append and conflict-safe update" makes an append whose natural key matches an existing item replay instead of adding a twin.
- `link-providers` rows show the pattern for per-deployment state: each row has a state in the `personal`, `hosted` and `business` columns, with a `reason`.
- `source-formats` rows show the pattern for code behind data: a row names a `parser` from a closed set that code implements.
- The edit tools already use a preview that returns a `review_token`, and a commit that must send that token unchanged.
- The command surface records each client's MCP elicitation modes, including `url`. The MCP SDK's `elicit_url` sends a person to a link out of band, so the data never passes through the client.
- `download_links.py` maps a short random id to a signed grant held in memory, which expires within minutes.
- Nothing pulls from a provider on a schedule, keeps a provider credential, or sends a list to another service.
- The first row's provider terms and API documentation were read before this change. D2 records the facts that the row carries.

## Goals / Non-Goals

**Goals**
- Declare each integration as data, with the smallest code that speaks its protocol.
- Send a reviewed list to a provider from any MCP client, without that provider's own MCP server.
- Pull a growing history from a provider into a collection, with no gap and no duplicate.
- Carry a provider's terms as checkable rules.

**Non-Goals**
- A generic HTTP mapping engine. Two providers do not justify it.
- Credential custody on Cloud cells.
- Cross-provider identity resolution beyond the identity fields that a row declares.
- Partnership terms, and any user interface specific to one provider.

## Decisions

### D1. Rows are data, adapters are code

A row holds everything that changes when a provider changes its terms or limits. An adapter holds only what changes when its protocol changes: request shapes, auth and paging. A provider's name appears only in its row and its adapter. No list, genre or other domain vocabulary enters code.

Why adapters, not a data-driven HTTP engine: an engine that maps any API from configuration is custom tooling with its own failure modes. Two providers need two small modules.

### D2. The `provider-integrations` registry

Each row carries these attributes. The registry schema declares the closed values, and code implements them.

| Attribute | Values | Meaning |
|---|---|---|
| `adapter` | closed set of shipped adapter modules | The module that speaks the protocol |
| `directions` | any of `outbound-delivery`, `inbound-pull`, `file-import` | What the row may do |
| `auth` | `none`, `user-token`, `oauth2` | What a connection needs |
| `endpoints` | documented paths | The only endpoints the adapter may call |
| `rate_limit` | count, period (`second`, `minute`, `hour`, `day`), scope (`client-address`, `credential`) | The documented limit |
| `item_bounds` | minimum and maximum items per send | The documented bounds |
| `item_fields` | provider field names, each required or optional | The fields of one item |
| `identity_fields` | names from `item_fields` | The fields that identify one item across pulls |
| `destinations` | label and provider value for each | The choices a person picks from |
| `consent_text`, `destination_text` | text | What a person sees before a send or a connection |
| `terms` | address, effective date, reading date, restrictions | The terms the row was checked against |
| `deployments` | `"on"` or `"off"` for `personal`, `hosted`, `business`, with `reason` | Where the row works |

A vault overlay binds a row to one of its collections and maps the collection's fields onto `item_fields`. An overlay may add a row only for an adapter that code ships. It cannot widen a shipped row's `directions`, `endpoints`, limit or `deployments`.

**Example row.**

The first example row is the Soundiiz playlist-import API. The facts below come from its public terms, effective 1 December 2026, and its public API documentation. This change records that reading; a later change to them is a row change.

- Its terms allow anyone to integrate its public API and MCP interfaces without prior agreement, within the scope that its documentation authorises. An endpoint found in network traffic is not an authorised API.
- Unless authorised, its terms forbid bypassing limits, including by multiplying accounts or keys. They also forbid reselling access, keys or interfaces, and presenting an integration as officially approved. They forbid using its data to build AI training datasets.
- Team sharing, resold access or a bespoke service needs a separate agreement.
- The import endpoint is `POST /go/import-playlist`. It takes no key and no account. A request needs `title` and a `tracklist` of 1 to 200 tracks. Each track needs `title`, and may carry `album`, `isrc` and `artists`. `sourceName`, `sourceLogo`, `description` and a `destination` name are optional.
- The response carries `shareUrl` and `expiresAt`. The link expires after 24 hours.
- The limit is 10 requests per minute for each client address. A request over it gets status 429 with `Retry-After`.
- Its keyed user API is in beta and may change. It reaches only data stored in that service: its playlists, favourites, syncs and smartlinks. It does not read a person's connected streaming libraries or listening history, and offers no incremental sync or webhooks. This change therefore gives it no inbound row.

| Attribute | Value |
|---|---|
| key | `soundiiz-playlist-import` |
| `adapter` | `playlist-import-http` |
| `directions` | `outbound-delivery` |
| `auth` | `none` |
| `endpoints` | `POST /go/import-playlist` |
| `rate_limit` | 10 per minute, scope `client-address` |
| `item_bounds` | 1 to 200 |
| `item_fields` | `title` required; `album`, `isrc`, `artists` optional |
| `destinations` | the provider's documented destination names; the request field is optional |
| `deployments` | `personal: "on"`, `hosted: "off"`, `business: "off"`; reason: "Cloud needs an agreement with the provider" |
| `terms` | effective 2026-12-01; restrictions: no limit bypass, no resale, no endorsement claim, no training use |

**Pack location.** The registry declaration ships in core. Until pack operations land on main, the first row ships in a core pack. `add-domain-packs` moves it into the domain pack that consumes it, and deletes the core copy.

### D3. One closed adapter contract

An adapter implements the operations of its row's `directions`, and no others. The registry refuses a row whose adapter lacks one of them.

- **Outbound delivery.** `deliver(items, destination, row) -> Delivery` sends one reviewed list. `Delivery` holds the provider's link, its expiry and the count sent, or a typed refusal.
- **Inbound pull.** `pull(credential, cursor, row) -> Page` fetches one page. `Page` holds the response bytes that become a member, any deletions and the next cursor.
- **File import.** The row names an import mapping that the existing collection import reads. An adapter adds code only for an export that a mapping cannot describe.

Every adapter takes its HTTP transport as an argument. It never builds its own.

### D4. One door operation, one read and a connect link

- `manage_memory(operation="providers.send", arguments={"provider": ..., "list": ..., "destination": ..., "preview": true})` sends a list; the second call adds `review_token`. `list` names one collection item, or a saved query, whose rows map onto the row's `item_fields`. It is a door operation, so it adds no public tool and no tool text to every request.
- `inspect_memory(operation="sources.by_url")` with no argument lists the provider rows with the rest of the connection's capabilities (`report-source-ingestion-state`). Each inbound row also carries its connection's state: last pull, cursor age and last error. No separate discovery read exists.
- `manage_memory(operation="providers.connect", arguments={"provider": ...})` starts a connection. It returns no credential and takes none.

**Credentials never travel in a tool call.** Tool arguments and replies pass through the client's model provider. A credential therefore enters by one of two paths:

1. The local CLI: `evermatter providers connect <row>` and `disconnect <row>`.
2. A short-lived connect link that the service serves. Where the client supports URL elicitation, the service sends the link through the SDK's `elicit_url`. Otherwise the reply carries the link, and the person opens it.

The connect link is a new single-use grant: a random id that names a signed grant bound to the caller, expiring within minutes. The service records the id in its state on first use and refuses it after that. The short download links in `download_links.py` stay reusable until they expire, so the connect link takes only their id-and-grant shape, not their reuse. The page behind it takes the token or runs the provider's OAuth flow, and stores the credential directly.

### D5. A person reviews every send

1. The agent calls `providers.send` with `preview: true`.
2. The service maps the list's rows onto `item_fields`, and validates them against `item_bounds`.
3. It answers with the exact items, any items it cannot map, the chosen destination, the `consent_text` and a `review_token`.
4. The agent shows the person that preview.
5. The person approves, and the agent calls again with the same arguments and the `review_token`.
6. The service sends only when the token matches.

The token binds the provider, the destination and a digest of the mapped rows, not the list's name. A list whose rows changed after the preview fails the match, even under the same name, and needs a new preview.

When the person picks no destination, the preview says that the request names none. Where the client supports MCP form elicitation, the service also asks the person directly at step 5. The reply after a send shows the link and its expiry.

**The delivery record.** After a send, the service records the delivery on the list's collection item, through the guarded collection mutation: provider, link, expiry, count and time. A send never waits on or fails because of that record. When the collection cannot hold it, such as a summary-mode collection that refuses row tools, the reply says that the delivery was not recorded and why.

### D6. Terms carried as rules

- The adapter calls only the row's `endpoints`. A test checks that every request's path is one of them.
- The adapter keeps the row's limit with one limiter per scope. For a `client-address` limit, the limiter is shared by the whole service process. A 429 answer stops sends until its `Retry-After` time has passed, and the reply says when to retry.
- No code spreads calls across addresses, accounts or keys.
- No reply, tool text or request field presents an integration as official, approved or partnered. `sourceName` names Evermatter as the sender only.
- Items from a provider carry provenance. No code path puts them in a dataset for training a model.

### D7. State per deployment

`deployments` decides whether a row works in this deployment's column. The service and `cellctl` read the same value. The capability listing shows a row that is `"off"` as off, with its `reason`, and its send refuses with that `reason`.

The first row is `"on"` for `personal` and `"off"` for `hosted` and `business`. A multi-user cell sends from one address, so the limit would serve every tenant. The provider's terms also reserve resold access to an agreement. Turning a Cloud column on is a pack change made after an agreement exists.

**Unit economics.** Keyless delivery costs €0 per user on the personal server. Cloud delivery costs whatever the provider's agreement prices it at.

### D8. Inbound pull feeds the existing import job

- **Custody.** The personal server keeps each credential in its service state root, outside the vault, encrypted with the service's key. A credential never appears in a page, a log, a reply, an export or a vault backup. Cloud cells offer no inbound pull until a custody design meets D10.
- **Target.** A pull's target is a derived collection, created in summary mode. No pull uses a row tool on it.
- **Pages become members.** Each pulled page is kept as a preserved member, with its SHA-256, under the connection's import source. The existing import job then imports that member with the row's mapping.
- **Cursor.** The pull advances the stored cursor only after the import log holds the member. A crash before that repeats the fetch. An identical page has the same SHA-256, so the import skips it. A crash inside a member reverts only that member.
- **Identity.** The row's `identity_fields` become the collection's natural key, so an item in two members maps to one item key. Task 5.6 tests that a repeated item adds no row.
- **Deletion.** A provider-reported deletion becomes a later member. The import keeps the last valid occurrence of a key. A derived collection replaces the whole row, and an item collection clears the named fields that a restated row lacks (`collection_store/importer.py`). Either way, a member with only the identity fields would lose the item's data. The pull therefore reads the item's current row through the collection's keyed query on its natural key, never by a scan and never through a row-writing tool, and the member repeats its last-known fields plus `removed_at_provider`. The import applies it as the item's newest state. Nothing is removed, and a rebuild replays it in order. A deletion for a key that no row holds writes nothing.
- **Schedule.** Each connection pulls on the existing job store, no more often than the row's limit allows and the person's setting asks.
- **Disconnection and reconnection.** Disconnecting deletes the credential, stops the schedule and keeps every member, row and the cursor. Reconnecting resumes from the stored cursor.
- **Provenance.** The import log records, for each member, the row key, the connection and the pull time. Each row's provenance is its member.
- **First shape.** The first inbound adapter fits a service that offers a full export file and a per-user token API with paged history. The export seeds the collection as members; the pull continues from the export's last item.

No pull scans the collection. Each page is one bounded member, and the import job's own bounds apply.

### D9. The terms rule for inbound rows

Every row records its terms reading. The registry refuses a row without one. A provider whose terms bar a durable copy or bulk retrieval gets no `inbound-pull` direction until a written agreement grants it. The row's `terms` then names the agreement. A review of each new row checks this.

File import of a person's own export stays allowed under such terms. The person requested that export and holds it, so importing it is not bulk retrieval by the service.

### D10. Requirements for Cloud credential custody

Cloud cells offer no inbound pull now. A future custody design for them must meet these requirements before any Cloud column turns an inbound row on:

1. **Credentials stay in the cell.** A credential is stored only inside the cell, wrapped under the cell's credential key. It never passes through a Kubernetes Secret, the control database or the control-plane web app, because a Secret persists in datastore history and snapshots.
2. **OAuth completes in the cell.** The cell runs the code exchange and generates the PKCE verifier (RFC 7636). PKCE stops a party that only intercepts the code. It does not stop an operator who starts the flow itself and substitutes its own challenge. So it protects a credential only when an Evermatter client that the cell can verify starts the flow. A connection started through operator-served pages has that interposition limit, and the connect text states it.
3. **Pulls run in the cell.** A scheduled pull runs in the cell, or in a cell job under the closed pod template of `contain-cloud-controller-compromise`. A platform scheduler may trigger a pull but never receives the credential or the pulled data.
4. **The tenant sees each credential.** The tenant can read each credential's provider, scope, issue and expiry dates, and revocation state. Deleting a cell deletes its credentials and calls the provider's revocation endpoint where one exists.
5. **The privacy text names the metadata.** The privacy text states that the operator can see pull destinations as network metadata.

## Risks / Trade-offs

- **The provider changes its API or terms.** Mitigation: the row records the reading date. A refused or changed response fails visibly and names the row.
- **The shared limit on the personal server.** Several agents on one server share 10 requests a minute. Mitigation: one limiter per process, and the reply says when to retry.
- **An agent skips the review.** Mitigation: the service sends only with a token that binds the previewed rows and destination, and asks the person directly where the client allows.
- **A connect link leaks.** Mitigation: it is single-use, bound to the caller and expires within minutes, and it carries no credential.
- **Provider-reported deletions are wrong.** Mitigation: deletion marks the item and removes nothing.

## Migration Plan

No stored data changes. The registry starts with one row. Rollback: turn the row's columns off, or revert the change; delivery records and pulled members stay as history.
