## ADDED Requirements

### Requirement: Provider integrations are registry rows

Each provider integration SHALL be one row of the `provider-integrations` vocabulary registry. A row SHALL declare its adapter, directions, auth kind, documented endpoints, rate limit, item bounds, item fields, identity fields, destinations, consent and destination text, terms reading and per-deployment state. Code SHALL branch only on the closed values that the registry schema declares, and never on a row key.

#### Scenario: A provider changes its limit
- **WHEN** a provider documents a new rate limit
- **THEN** a change to its row's `rate_limit` carries the new limit, with no code change

### Requirement: A vault overlay binds rows and cannot widen them

A vault overlay MAY bind a row to one of its collections and map the collection's fields onto the row's item fields. An overlay MAY add a row only for an adapter that code ships. An overlay SHALL NOT widen a shipped row's directions, endpoints, rate limit or per-deployment state.

#### Scenario: An overlay turns on a Cloud column
- **WHEN** a vault overlay sets a shipped row's `hosted` state to `"on"`
- **THEN** the registry refuses the overlay entry and names the field

### Requirement: One closed adapter contract

An adapter SHALL implement the operations of its row's directions and no others: outbound delivery, inbound pull with a cursor, and file import. The registry SHALL refuse a row whose adapter lacks one of its directions. An adapter SHALL take its HTTP transport as an argument. A provider's name SHALL appear only in its row and its adapter.

#### Scenario: A row claims a direction its adapter lacks
- **WHEN** a row declares `inbound-pull` and its adapter implements only outbound delivery
- **THEN** the registry refuses the row and names the missing operation

### Requirement: File import reuses the collection import

A row's file-import direction SHALL name an import mapping that the existing collection import reads. An adapter SHALL add code for file import only when a mapping cannot describe the export. A second import of the same export SHALL add no item. File import of a person's own export SHALL stay allowed when the provider's terms bar the service's bulk retrieval.

#### Scenario: The same export imported twice
- **WHEN** a person imports the same provider export twice into one collection
- **THEN** the second run adds no item, and the collection's count equals the export's rows

#### Scenario: A person's own export under restrictive terms
- **WHEN** a provider's terms bar bulk retrieval and a person imports the export that the provider gave them
- **THEN** the import runs, and the row still declares no inbound pull

### Requirement: Sending is a door operation

A send SHALL be the door operation `manage_memory(operation="providers.send")`. It SHALL add no public tool.

#### Scenario: The tool list after this change
- **WHEN** a client lists the public tools after this change ships
- **THEN** the list holds no new tool, and `providers.send` appears among the `manage_memory` operations

### Requirement: A person reviews every send

A `providers.send` preview SHALL map the list's rows onto the item fields and check the item bounds. It SHALL answer with the exact items, the items it cannot map, the destination, the consent text and a `review_token`. The token SHALL bind the provider, the destination and a digest of the mapped rows, not the list's name. Where the client supports MCP form elicitation, the service SHALL also ask the person before sending.

#### Scenario: An agent sends without a preview
- **WHEN** an agent calls `providers.send` without a `review_token`
- **THEN** the service sends nothing and tells the agent to preview the list first

#### Scenario: The rows changed after the preview
- **WHEN** an agent sends a `review_token` for a list whose rows changed after the preview, under the same name
- **THEN** the service sends nothing and asks for a new preview

### Requirement: A send checks the item bounds before sending

The service SHALL refuse, before any request leaves, a list whose item count lies outside the row's item bounds or whose items lack a required item field. The refusal SHALL name the bound or the field and the items concerned.

#### Scenario: A list above the bound
- **WHEN** an agent previews a list of 250 items for a row whose bounds are 1 to 200
- **THEN** the preview refuses, names the bound, and no request reaches the provider

### Requirement: A send shows its link and records the delivery

After a send, the reply SHALL show the provider's link and its expiry. The service SHALL then record the delivery on the list's collection item, through the guarded collection mutation, with the provider, link, expiry, item count and time. A send SHALL NOT wait on or fail because of that record. When the collection cannot hold it, the reply SHALL say that the delivery was not recorded and why.

#### Scenario: A delivered list
- **WHEN** a reviewed send of 12 items succeeds
- **THEN** the reply shows the link and its expiry
- **AND** the list's collection item records the provider, link, expiry, the count 12 and the time

#### Scenario: A list in a collection that cannot hold the record
- **WHEN** a reviewed send succeeds from a summary-mode collection that refuses row tools
- **THEN** the reply shows the link, and says that the delivery was not recorded because the collection takes rows only from imports

### Requirement: An adapter calls only documented endpoints

An adapter SHALL send requests only to the endpoints that its row documents. It SHALL NOT call an endpoint found in network traffic or anywhere else outside the provider's documentation.

#### Scenario: Every request path is documented
- **WHEN** the adapter tests run against recorded responses
- **THEN** every request's method and path is one of the row's `endpoints`

### Requirement: An adapter keeps the documented limit

An adapter SHALL keep its row's rate limit with one limiter per limit scope. A `client-address` limit SHALL be shared by the whole service process. A 429 answer SHALL stop sends until its `Retry-After` time has passed, and the reply SHALL say when to retry. No code SHALL spread calls across addresses, accounts or keys to raise a limit.

#### Scenario: Over the limit
- **WHEN** the provider answers 429 with `Retry-After: 30`
- **THEN** the service sends nothing to that provider for 30 seconds, and the reply says when to retry

### Requirement: No integration claims endorsement

No reply, tool text, row text or request field SHALL present an integration as official, approved or partnered with the provider, unless the row's terms name a written agreement that allows it.

#### Scenario: The sender name in a request
- **WHEN** an adapter fills a request's sender field
- **THEN** it names Evermatter as the sender, and no text says that the provider endorses it

### Requirement: Provider data enters no training set

Every item that a pull or an import brings from a provider SHALL carry provenance that names its row. No code path SHALL put such an item into a dataset for training a model.

#### Scenario: Pulled items keep their origin
- **WHEN** a pull files items from a provider
- **THEN** each item names the row it came from

### Requirement: Each deployment column decides where a row works

Each row SHALL carry a state, `"on"` or `"off"`, for each deployment column, with a reason, as `link-providers` rows do. The service and `cellctl` SHALL read the same value. A send through a row that is `"off"` SHALL refuse with its reason. A keyless row whose limit applies per client address SHALL ship `"off"` in every multi-user column until an agreement with the provider exists.

#### Scenario: A Cloud cell and a keyless row
- **WHEN** an agent on a Cloud cell calls `providers.send` for a keyless row whose `hosted` state is `"off"`
- **THEN** the service sends nothing and repeats the row's reason

### Requirement: The capability listing shows each provider row

`inspect_memory(operation="sources.by_url")` with no argument SHALL list each provider row with its directions, destinations and state in this deployment's column, with the reason of a row that is off. For each inbound connection it SHALL report the last pull time, the cursor's age and the last error. It SHALL NOT return a credential or any part of one. No separate provider read SHALL exist.

#### Scenario: A personal server with one connection
- **WHEN** an agent calls `sources.by_url` with no argument on a personal server with one inbound connection
- **THEN** the reply lists the provider rows and their states, and the connection's last pull, cursor age and last error

### Requirement: Credentials stay outside the vault and outside tool calls

A credential SHALL NOT travel in a tool argument or a tool reply. The personal server SHALL keep it encrypted in its service state root, outside the vault. A credential SHALL NOT appear in a page, a log, a reply, an export or a vault backup. Cloud cells SHALL offer no inbound pull until a custody design meets the Cloud custody requirements below.

#### Scenario: A failed pull
- **WHEN** a pull fails with an authentication error
- **THEN** the error names the connection and how to reconnect, and carries no part of the credential

### Requirement: A credential enters by the CLI or a short-lived connect link

A credential SHALL enter only through the local CLI or through a connect link that the service serves. `providers.connect` SHALL send that link through MCP URL elicitation where the client supports it, and otherwise return it in the reply. The link SHALL name a signed, single-use grant bound to the caller that expires within minutes.

#### Scenario: A client with URL elicitation
- **WHEN** an agent calls `providers.connect` from a client that supports URL elicitation
- **THEN** the service sends the connect link by URL elicitation, and the tool reply carries no credential

#### Scenario: A client without URL elicitation
- **WHEN** an agent calls `providers.connect` from a client without URL elicitation
- **THEN** the reply carries the connect link for the person to open, and no credential

#### Scenario: A used connect link
- **WHEN** someone opens a connect link a second time, or after it expired
- **THEN** the page refuses and stores nothing

### Requirement: Each pulled page becomes a preserved member

A pull SHALL keep each fetched page as a preserved member with its SHA-256, and SHALL feed it to the existing collection import job. Its target SHALL be a derived collection in summary mode, and no pull SHALL use a row tool on it. The pull SHALL store the next cursor only after the import log holds the member. A pull SHALL run on the existing job store, no more often than the row's limit and the person's setting allow.

#### Scenario: A crash before the cursor moves
- **WHEN** the service stops after a page's member was imported but before the cursor was stored
- **THEN** the next pull fetches the page again, the import skips the identical member, and no row is added twice

#### Scenario: Overlapping pulls
- **WHEN** two incremental pulls cover overlapping windows
- **THEN** the collection holds every item once, with no gap between the windows

### Requirement: Identity fields make one item key

A row's identity fields SHALL become the target collection's natural key, so an item that two members hold maps to one item key. No pull SHALL scan the collection.

#### Scenario: An item seen twice
- **WHEN** a pull returns an item that an earlier member already holds
- **THEN** the collection still holds one row for that item

### Requirement: A provider-reported deletion is a later member

When a provider reports that an item was deleted, the pull SHALL read the item's row by its item key, never by a scan. It SHALL write a later member whose row repeats that row's last-known fields and adds `removed_at_provider` with the time. The import SHALL apply it as the item's newest state. No row SHALL be removed, and a rebuild from the members SHALL reproduce it. A deletion for a key that no row holds SHALL write nothing.

#### Scenario: A deleted item
- **WHEN** a pull reports that a previously filed item was deleted at the provider
- **THEN** the item stays in the collection and records when the provider removed it

#### Scenario: The last-known fields survive a deletion
- **WHEN** a pull reports the deletion of an item whose row holds a title and a creation time
- **THEN** after the import, the row still holds that title and creation time, and records `removed_at_provider`

#### Scenario: A rebuild after a deletion
- **WHEN** the collection's rows are rebuilt from its preserved members
- **THEN** the deleted item again records when the provider removed it

### Requirement: Reconnection resumes from the cursor

Disconnecting SHALL delete the credential, stop the schedule and keep every member, row and the stored cursor. Reconnecting with a new credential SHALL resume from the stored cursor.

#### Scenario: A revoked and renewed token
- **WHEN** a person's token is revoked, and the person connects again with a new token
- **THEN** the next pull resumes from the stored cursor, with no gap and no duplicate

### Requirement: Each pulled item records its provenance

The import log SHALL record, for each pulled or imported member, its row key, its connection or import job, and the time of the pull or import. Each row SHALL name its member.

#### Scenario: Provenance after a pull
- **WHEN** an agent reads an item that a pull filed
- **THEN** the item's member names its provider row, its connection and its pull time

### Requirement: Every row records its terms reading

Every row SHALL record the terms it was checked against: the address, the effective date, the reading date and the restrictions found. The registry SHALL refuse a row without that record. A provider whose terms bar a durable copy or bulk retrieval SHALL get no inbound-pull direction until a written agreement grants it, and the row's terms SHALL then name that agreement.

#### Scenario: A row without a terms reading
- **WHEN** a pack adds a row with no `terms` record
- **THEN** the registry refuses the row and names the missing field

#### Scenario: Terms that bar a durable copy
- **WHEN** a provider's terms bar a permanent copy of its data and no written agreement exists
- **THEN** its row declares no inbound pull

### Requirement: Cloud credentials stay inside the cell

Before a Cloud column turns an inbound row on, its custody design SHALL store each credential only inside the cell, wrapped under the cell's credential key. A credential SHALL NOT pass through a Kubernetes Secret, the control database or the control-plane web app.

#### Scenario: A Cloud tenant connects a provider
- **WHEN** a Cloud tenant connects a provider under that design
- **THEN** no Secret, control database row or control-plane store holds the credential or a wrapped copy

### Requirement: Cloud OAuth completes in the cell and states its limit

On Cloud, the cell SHALL run the OAuth code exchange and generate the PKCE verifier (RFC 7636). A connection started through operator-served pages SHALL state that PKCE does not stop an operator who starts the flow and substitutes its own challenge. Only a flow that an Evermatter client verified by the cell starts SHALL claim that protection.

#### Scenario: A connection started from an operator-served page
- **WHEN** a Cloud tenant starts a provider connection from a page that the operator serves
- **THEN** the connect text states the interposition limit before the person authorises

### Requirement: Cloud pulls run in the cell

On Cloud, a scheduled pull SHALL run in the cell, or in a cell job under the closed pod template. A platform scheduler MAY trigger a pull, but SHALL NOT receive the credential or the pulled data.

#### Scenario: A platform scheduler triggers a pull
- **WHEN** a platform scheduler triggers a Cloud tenant's pull
- **THEN** the pull runs in the cell, and the scheduler receives neither the credential nor any pulled item

### Requirement: The tenant sees and revokes each Cloud credential

On Cloud, the tenant SHALL be able to read each credential's provider, scope, issue date, expiry date and revocation state. Deleting a cell SHALL delete its credentials and call each provider's revocation endpoint where one exists.

#### Scenario: A cell is deleted
- **WHEN** an operator deletes a cell that holds a provider credential
- **THEN** the credential is deleted, and the provider's revocation endpoint is called where the row documents one

### Requirement: The privacy text names pull destinations as metadata

Before a Cloud column turns an inbound row on, the privacy text SHALL state that the operator can see pull destinations as network metadata.

#### Scenario: A tenant reads the privacy text
- **WHEN** a tenant reads the Cloud privacy text after inbound pull ships
- **THEN** it says that the operator can see which providers a cell pulls from
