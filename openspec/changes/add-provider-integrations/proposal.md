# Proposal

## Why

A person keeps lists in Evermatter, such as a playlist in a collection, and wants them in another service. A person also keeps data in other services, such as a listening history, and wants it in Evermatter as it grows. Evermatter has neither direction.

- An agent can only hand a list over by copying it into another tool by hand, or by installing that service's own MCP server.
- Exports arrive once and go stale. Nothing pulls new items with a cursor, keeps a credential safely, or reconnects after a token expires.
- Each new service would need bespoke code with its own rules for limits, identity and consent.

Evermatter is the substrate, and other services are integrations that it can use. An integration is a declared capability: a registry row that says what the service does, and a small adapter that speaks its protocol.

## What Changes

- **A `provider-integrations` registry.** Each row is data: the directions it supports, its auth kind, its documented endpoints and rate limit, its item bounds, the consent and destination text a person sees, the identity fields of its items, its target collection, its terms reading and its state in each deployment column.
- **One closed adapter contract.** An adapter is a small protocol module with HTTP calls, auth and paging. It implements some of three operations: outbound delivery, inbound pull with a cursor, and file import. Code branches on a row's closed attributes, never on its key.
- **Outbound delivery first.** A door operation, `manage_memory(operation="providers.send")`, sends a reviewed list to a provider. It adds no public tool. The person sees the exact items and the chosen destination before each send, and the expiring link after it. The review token binds a digest of the rows. The delivery is recorded on the list's collection item where the collection can hold it; a send never waits on that record. The first row uses a keyless public playlist-import API.
- **Terms carried as rules.** An adapter calls only documented endpoints, honours the documented limit and its retry time, and never spreads calls across addresses or keys to raise a limit. No text presents an integration as official or partnered. No data from a provider enters a training set.
- **State per deployment.** Each row has a state in each deployment column, as `link-providers` rows do. The first row is on for the personal server and off on multi-user Cloud. Cloud needs an agreement with the provider, because its terms reserve resold access and one shared address limit would serve every tenant.
- **One capability read.** `inspect_memory(operation="sources.by_url")` with no argument lists the provider rows with the connection's other capabilities (`report-source-ingestion-state`), with each inbound connection's state. No separate read exists.
- **Credentialed inbound pull second.** A credential never travels in a tool argument or reply. A person connects a provider through the local CLI, or through a short-lived connect link that the service serves: by MCP URL elicitation where the client supports it, otherwise as a link in the reply. Each pulled page becomes a preserved member that the existing import job imports into a summary-mode collection. Deletions arrive as later members. The cursor advances after the member's import, and reconnection resumes from it. The first inbound shape is a service that offers a full export file and a per-user token API with paged history.
- **File import.** An adapter imports a person's export file into the target collection, with the same identity and provenance rules. A second run adds no duplicates.
- **A terms rule.** Every row records the terms it was checked against. A provider whose terms bar a durable copy or bulk retrieval gets no inbound pull until a written agreement grants it. File import of a person's own export stays allowed.
- **Requirements for Cloud custody.** Cloud cells offer no inbound pull. A future custody design must keep credentials and pulls inside the cell, complete OAuth with PKCE in the cell and state its limit, show the tenant each credential, revoke on cell deletion, and state that pull destinations are visible as network metadata.

**Unit economics.** Keyless delivery costs €0 per user on the personal server. Cloud delivery costs whatever the provider's agreement prices it at.

**Default-off and soft fail.** Nothing sends or pulls until a person asks. An inbound pull runs only for a connection that a person made. A provider outage, a refused request or an expired credential answers with a visible error that names the fix. Nothing else in Evermatter changes. No model runs.

**Two deliveries.** Outbound delivery and file import hold no credentials, so they ship first with one review pass. Inbound pull holds credentials, so it ships second with the risk lens and two review passes.

**Out of scope.** The design of credential custody on Cloud cells, beyond the requirements it must meet; partnership terms; cross-provider identity resolution beyond the row's identity fields, and any provider-specific user interface. The first row's provider also offers a keyed user API. Its documentation shows that it reaches only data stored in that provider, not a person's streaming libraries or listening history, so it is no inbound source here unless a future agreement widens it.

## Capabilities

### New Capabilities

- `provider-integrations`: the registry, the adapter contract, outbound delivery with review, the terms rules, inbound pull with custody and cursor, file import and the per-deployment state.

### Modified Capabilities

None.

## Impact

- Code: a registry declaration and loader, an adapter package with one module per protocol, the `providers.send` and `providers.connect` door operations, the provider rows in the capability listing, a connect page behind a short-lived link, a pull scheduler on the existing job store that writes members for the import job, a credential store in the service state root, and a CLI command to connect and disconnect.
- Vocabulary: a `provider-integrations` pack. Its rows move into the domain pack that consumes them once pack operations land (`add-domain-packs`).
- Tool surface: no new public tool. Two new `manage_memory` operations; the tool-surface contract and the hosted renders follow.
- Dependencies: a pull's target is a summary-mode derived collection, which needs the collection store (`move-structured-collections-to-sqlite`). The capability listing comes from `report-source-ingestion-state`.
- Cloud: every row ships off on Cloud columns until a rate plan or a written agreement exists for it.
