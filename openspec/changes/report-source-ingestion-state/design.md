# Design

## Context

Three surfaces report part of a Source's state today:

- `save_source` returns one closed outcome for a link (`saved`, `saved_link_only`, `refused` and the others in `link-acquisition`). Its acquisition record and ref expire after 30 days.
- A media job reports `pending`, `running`, `blocked`, `failed` or `completed` for one extraction.
- `inspect_memory(operation="sources.by_url")` lists at most five Sources for a canonical address, with `holds_content` and `keeps_original`.

No surface says which enrichments a Source holds, which are on the way and which this connection can never produce. A fetch that met a text and data mining reservation records it as a sentence in `why_captured`. The connection's routes and engines are visible only on operator surfaces (`doctor`, `resource_status`).

The duplicate and canonical-address checks already answer for the caller's vault only. On Cloud, the broker fetches under a signed grant and keeps no copy.

## Goals and non-goals

Goals:

- One read tells an agent what Evermatter holds for one Source, what is pending, and what it cannot get, with the next action for each.
- One read tells an agent, before a save, what this connection does with an address.
- Every Source records how, when, by whom and on which legal basis it was acquired.
- Retention follows the legal basis, and the label set is data.

Non-goals:

- Identifying an item from a title or a screenshot. The client agent does that with its own search and vision.
- Any new acquisition route. Route changes stay with `link-acquisition`.
- Checking who owns an upload, or inspecting private uploads for any purpose.
- Deleting or rewriting any stored original or Source by default.

## Decisions

### D1. The state read extends `sources.by_url`

`sources.by_url` takes at most one of `url` and `source`:

- With `source`, a Source ref or a vault path, the reply carries that one Source's full enrichment record, with its live states.
- With `url`, each listed Source carries its stored enrichment record, and the `source` call that reads its live states.
- With neither, the reply is the connection-wide capability listing of D5. It also lists the `provider-integrations` rows, so no separate discovery read exists.

The skill tells an agent to call `sources.by_url` before a save, so the agent already makes this call. A new tool would add tool text to every request and give the agent a second lookup to choose between. The archived `inspect-captured-source-inventory` change added `cell-service-identity`, a content-free discovery read. That read serves another service before it sends a credential, so it cannot carry one caller's Sources or column.

### D2. Enrichment kinds are registry data

A new core pack, `enrichments`, holds one entry for each kind. The shipped entries are `original`, `transcript`, `diarization`, `keyframes`, `ocr`, `embeddings`, `metadata`, `comments` and `audio`. The name "enrichment" avoids a clash with the existing `modalities` registry, which classifies units.

Each entry has these attributes:

- `applies_to`: the extraction kinds for which the kind applies, such as `audio`, `video`, `image` and `pdf`, plus `link` for a Source that holds no original. The extraction kinds are the closed set that `media_types.py` derives from file extensions; the registry schema declares that set and rejects any other value.
- `reader`: how code finds a `present` entry. The value comes from a closed set that the registry schema declares and code implements: `original-file`, `extracted-text`, `timed-lines`, `speaker-turns`, `frame-pages`, `ocr-text`, `vectors`, `supplied-metadata`, `discussion-page` and `audio-stream`.
- `engine`: the media engine that produces the kind, when one does.
- `required`: whether the kind counts toward `complete` even when this connection cannot produce it. Only `original` ships as required.
- `per_file_choice`: the existing intake choice that requests the kind, from a closed set that code implements. Today the set holds only `diarize`, which `diarization` names.

Code branches on `reader`, `required` and `per_file_choice` values only, never on an entry key. A vault may relabel or retire an entry. A new kind needs a `reader` that code implements, so new kinds ship in the pack, as new vendor formats do in `source-formats`.

The entries that apply to a Source are those whose `applies_to` names the Source's extraction kind, plus each kind that the save's `wants` named (D6).

### D3. States, and where each one comes from

| State | Meaning | Source of the state |
|---|---|---|
| `present` | The Source holds the enrichment. | The derivative filed with the Source, found through the entry's `reader`. |
| `pending` | Work is queued, running or waiting. The reason says which. | The Source's job or upload record. |
| `failed` | The work failed. The next action names the retry. | The Source's job record. |
| `refused` | A policy stopped the acquisition. The reason names the row or the signal. | The provenance written at filing. |
| `unavailable` | The Source cannot hold the enrichment on this connection. | The provenance written at filing, or a job blocked as the table below says. |

A blocked job maps by its typed `blocked_reason`, the closed set that `media_jobs.py` implements:

| `blocked_reason` | State | Reason and next action |
|---|---|---|
| `memory_blocked` | `pending` | "waiting for memory"; the job returns by itself |
| `engine_disabled` | `unavailable` | names the engine that the deployment switched off |
| `engine_unavailable` | `unavailable` | names the engine software that could not load; the operator installs it |
| `hydration_too_large` | `unavailable` | "the original is larger than this store can restore"; a larger capacity and a retry clear it |
| `over_budget` | `unavailable` | "the file exceeds this deployment's processing budget"; no next action, as `media_jobs.py` records |
| `child_crashed` | `failed` | how the media process died; a new release retries it, or the caller retries sooner |
| NULL | `unknown` | "blocked; reason not recorded", such as an old compute-runtime failure that recovery moved to blocked |
| any other value | `unknown` | the stored value, such as one a newer release wrote |

Examples:

- A link-only save files `original` as `unavailable` with the reason "link only: the item itself is not held".
- A Source with a transcript and no recording has `transcript` `present` and `original` and `audio` `unavailable`.
- A fetch that met a TDMRep reservation files `original` as `refused` and names the reservation.

**Completion.** The reply carries two flags:

- `complete: true` when every applicable required kind, and every applicable optional kind that this connection can produce, is `present`. `original` is required, so it always counts. An optional kind that this connection cannot produce reads `unavailable` or `refused` and does not count.
- `settled: true` when no entry is `pending`, so nothing more is coming.

A link-only or transcript-only Source therefore reads `complete: false` and, once nothing is pending, `settled: true`. So does a Source whose original was deleted after derivation. The reply's first line names each entry that is not `present`, such as "Settled; link only: the recording is not held."

When the Source's job or upload records cannot be read, the reply answers `state: unknown` with the reason. It reports no entry from a guess.

### D4. Provenance is written onto the Source at filing

Filing writes an `acquisition` block into the Source's frontmatter:

- `route`: the intake route of D9, such as `page-capture`, `upload` or `provider-pull`;
- `acquired_at`: the filing time in UTC;
- `actor`: the principal's kind (`person`, `agent` or `service`) and the client name when the connection reports one;
- `legal_basis`: the label of D9, or `unlabelled`;
- `opt_out`: the results of D10;
- `limited_by`: the `link-providers` row key and its reason, when a row's verdict limited the fetch;
- `requested`: the caller's address, its reason and its `wants`, so the acquisition request lives with the Source.

A later enrichment adds its own entry under `enrichments` with its route, time and actor, such as the publisher's captions or the service's speech recognition. A correction never rewrites the `acquisition` block.

Every hash or signature that provenance stores carries its algorithm identifier, such as `{"algorithm": "sha256", "value": "..."}`. A reader never infers the algorithm from a value's length.

The Source is the only durable home. An acquisition record expires after 30 days, and a media job record is pruned after it settles.

### D5. The connection block is the capability read

Every `sources.by_url` reply carries `connection`. With `url` or `source`, it describes one address:

- `route`: the verdict of this deployment's column and overrides for the address, with the row's reason. A host row gives one route, such as a fetch route, `link-only` or `off`.
- When no host row matches, the route depends on the response type. The block then reads "depends on the response type" and lists the outcome for each content-type row and for the fallback row.
- `produces`: for each outcome, the enrichment kinds that this connection can produce now, from the row and the deployment's engine set.
- `on_request`: the kinds that `wants` may queue on this deployment (D6).

With neither argument, the block lists every `link-providers` row's verdict in this column, the engines that are on, the kinds each extraction kind can produce, the `on_request` kinds, and each `provider-integrations` row with its directions and its state in this column.

The block reads the pack rows and the engine state only. It reads no vault content, so it costs the same on every vault. A `source` read reports the block for the Source's own address, when it has one.

### D6. `save_source` takes `wants`

`wants` lists enrichment kinds, such as `["transcript", "keyframes"]`. It queues an optional enrichment only when two conditions hold:

1. The engine that produces the kind is installed and on.
2. The deployment's `on_request` setting lists the kind. The setting ships empty, so nothing is queued by default.

The reply carries one line for each kind:

- `will-produce`: the default pipeline produces it anyway;
- `queued`: the request queues it when the original lands;
- `present`: the Source already holds it;
- `not-queued`, with the reason: the material does not apply, the connection keeps only the link, the engine is missing, or the deployment does not allow the kind on request.

Filing records the requested kinds, so a later state read lists them even when the material does not apply, such as keyframes on a link-only Source.

A kind with a `per_file_choice` goes through that choice, never through `on_request`. `wants=["diarization"]` sets the item's `diarize` choice to true. The automatic-media-processing spec already lets that per-file choice override the deployment default. A call that also sends `diarize: false` is refused and names the conflict. So one request cannot get two outcomes.

A `wants` entry never changes the route, a policy or a deployment setting. An unknown kind is refused with the list of known kinds. `wants` does not stop a call from being a fetch request, because it is not part of `options`.

### D7. Agent-supplied metadata is kept and labelled

`save_source` takes a top-level `metadata` object with the closed keys `creator` (at most 200 characters), `published` (an ISO 8601 date at day, month or year precision) and `description` (at most 5,000 characters). It is top-level for the reason that D6 gives.

The Source stores the object under `supplied_metadata`, with `supplied_by` set to the actor kind. The `metadata` entry is then `present`, with that actor in its provenance. A caller-supplied `title` is marked the same way. Every read labels these fields as supplied by the agent or the person. The service never verifies them and never presents them as read from the item.

The `save_source` description budget rises for `wants` and `metadata`. The task raises it deliberately in `tests/test_tool_schema_budget.py`, as `acquire-sources-from-links` did.

### D8. Legal-basis labels are registry data with closed retention behaviours

A new core pack, `legal-bases`, holds the six labels. Each entry has these attributes, from closed sets that the registry schema declares and code implements:

- `retention`: one of `keep-original`, `delete-after-derivation` and `reference-only`;
- `natural_person_only`: true for `user-private-copy`;
- `declarable`: true when a person may declare the label on an upload;
- `default_for`: the intake routes, and when needed the column or the tenant's person kind, for which the label is the default (D9).

Code branches on these attributes only, never on a label's key. The declaration of D9 accepts a label because its `declarable` is true, not because of its name.

| Label | Shipped `declarable` | Shipped retention |
|---|---|---|
| `user-private-copy` | false | `keep-original` |
| `owned-or-licensed` | true | `keep-original` |
| `tdm-temporary` | false | `keep-original` |
| `derived` | false | `keep-original` |
| `reference` | false | `reference-only` |
| `personal-data-import` | false | `keep-original` |

The proposed default for `tdm-temporary` is `delete-after-derivation`. It deletes the originals that fetches keep today, so it waits on the owner's ruling. The shipped value keeps today's behaviour. If that default ships, those Sources read `complete: false` and `settled: true` for good, and the first line says that the original was deleted after derivation.

The behaviours:

- `keep-original` keeps the original, as today.
- `delete-after-derivation` deletes the original once every applicable enrichment has settled. The Source keeps a receipt, and `original` reads `unavailable` with "deleted after derivation; receipt kept".
- `reference-only` keeps the link and the metadata and no copy.

**The receipt.** It names the deleted original by a keyed digest: HMAC-SHA-256 under a key that the vault holds, with its algorithm identifier. It never names the original by a plaintext file name. It also holds the size, the deletion time, the label and `copies_expire_at`. That is the date when the service's backup and media-store copies of the original expire. Where the service does not manage the backup, the date reads `unknown`.

A vault overlay, or the deployment setting on Cloud, may change a label's retention. A change applies only to Sources filed after it. Filing reads the behaviour at that time, so no setting change deletes an existing original. An `unlabelled` Source keeps its original.

### D9. The route, the column and the tenant set the label

**The tenant's person kind.** The `legal-bases` pack's `columns` map gives each deployment column a person kind: `personal` and `hosted` are `natural`, and `business` is `legal`. A Cloud cell takes its kind from its column. A personal server is `natural` unless its own setting says `legal`.

**The intake routes.** Filing takes the label from this table, which the pack's `default_for` values hold:

| Intake route | Natural-person tenant | Legal-person tenant |
|---|---|---|
| Page fetch (`page-capture`, `direct-http`) on a personal server | `user-private-copy` | `tdm-temporary` |
| Page fetch in a Cloud column | `tdm-temporary` | `tdm-temporary` |
| Link-only save | `reference` | `reference` |
| `save_source` with `content` | `user-private-copy` | the tenant's upload label |
| `save_source` with `files` | `user-private-copy` | the tenant's upload label |
| `upload_files` | `user-private-copy` | the tenant's upload label |
| `evermatter save` | `user-private-copy` | the tenant's upload label |
| `save_evidence` | `user-private-copy` | the tenant's upload label |
| `imports.file`, an export that `source-formats` recognises | `personal-data-import` | `personal-data-import` |
| `imports.file`, any other file | `user-private-copy` | the tenant's upload label |
| `media.attach_speech` | `derived` | `derived` |
| Provider pull (`add-provider-integrations`) | `personal-data-import` | `personal-data-import` |
| Cloud vault import | the label the imported Source carries | the same, except that `user-private-copy` reads `unlabelled` |
| The service's own derivation | `derived` | `derived` |

A personal server fetches for its own owner, so a natural-person owner's fetch is a private copy. A page that reserves text and data mining and that the personal column keeps is therefore labelled `user-private-copy`, as the owner's other copies are. A Cloud cell's fetch is the service's, so it is labelled `tdm-temporary`.

A route that the table does not list, and an imported Source with no label, read `unlabelled`. The reply names the route and says that it has no default label. Filing never guesses a label.

**Declaration.** A person may declare a label on an upload with `options={"legal_basis": ...}` when that label's `declarable` is true. In the shipped pack only `owned-or-licensed` is declarable. Nothing checks the declaration, and the Source records who declared it.

**Legal-person tenants.** A legal-person tenant never receives `user-private-copy`, and no `natural_person_only` label can be its upload label.

- `cellctl` validates the cell's upload label when an operator changes the cell's column. It refuses a change to a `legal` column without an upload label, or with a `natural_person_only` one.
- Reconcile never fails closed. A cell whose column is `legal` and whose upload label is missing or invalid still renders and serves. Its uploads read `unlabelled`, and `cellctl` status names the missing setting.

No code path inspects the content of an upload to choose a label or to check ownership.

### D10. Opt-out results are fields, and terms reservations use host rows

A fetch stores what it found as closed values that the protocols define:

- `robots`: `allowed`, `disallowed`, `unreachable` or `not-checked`;
- `tdmrep`: `reserved`, `not-reserved`, `unreachable` or `not-checked`, with the policy address when one is given;
- `tdm_reservation_header`: `present`, `absent` or `not-checked`;
- `tdm_reservation_meta`: the page's `tdm-reservation` meta tag, which `acquisition_policy.py` already reads, as `present`, `absent` or `not-checked`.

The fetch stops appending the reservation to `why_captured`. Existing Sources keep their text.

A reservation made in a site's terms is honoured through a host row in `link-providers`, the shape that the `terms-forbid-storing` row uses: link-only in the columns where the service fetches, with a `reason`. The Source records the row key and reason in `limited_by`.

### D11. No sharing across tenants

The duplicate check, any fetch cache and any transcript cache answer within one vault. Two tenants that save the same address cause two fetches and keep two copies. The broker keeps no copy, as `link-acquisition` already requires. Any future cache keys its entries by vault.

### D12. Takedown acts on one specific notice

The Cloud operator receives a notice. The notice must name an item through a reference that resolves to exactly one item in one vault, such as a Source ref. The operator runs a `cellctl` takedown command with the notice id and that reference. The command:

1. disables every read of that item through every surface;
2. keeps the item and its original, unreadable, for an appeal;
3. records the notice id, the time, the item and the action on the item;
4. tells the tenant through the cell's existing notice channel.

The command never searches content, never lists other items and never matches a hash across vaults. A notice that names no resolvable item is answered as not actionable, without a search. A personal server has one owner and needs no takedown route.

Where the operator cannot read a vault's content, the command acts only on a reference that the operator can see, such as a shared link or an artefact identifier, or with the tenant's cooperation. How such a vault answers a notice that names only content is deferred.

### D13. Provenance and requests stay inside the vault

On Cloud, the enrichment record, the provenance, the labels and the acquisition requests live inside the vault, which the cell's keys encrypt. No control-plane store, such as the control database, holds their content, titles, source addresses or acquisition queries.

Work queued for this change runs in the cell. A job record or queue payload stored outside the cell carries only ciphertext under the cell's keys. The broker's fetch is a live request, not a stored payload: it carries the one address it fetches, and the gateway's `acquire` grant carries only that address's SHA-256.

This is a stated limit. Today the broker sees each fetched address and the bytes it returns. The Cloud privacy text states that the operator can see the address and content of each link that a cell fetches.

A vault that the operator cannot read needs more. Before such a vault offers link fetches, the cell fetches through a tunnel that shows the operator only the destination host. That vault's privacy text states that the operator sees only the host.

### D14. Scale bound

- A `source` read reads one Source's frontmatter, its derivatives through the readers, and its own job and upload records by key.
- A `url` read lists at most five Sources and reads only their stored records.
- The connection block, and the listing with no argument, read pack rows and the engine state. Their size grows with the packs, not with the vault.
- No read scans the vault, the job store or the upload store, so cost does not grow with vault size.

## Risks and trade-offs

- A Source filed before this change has no `acquisition` block. Its entries come from its derivatives, and its provenance reads "not recorded: filed before provenance was kept". No backfill runs.
- The proposed deleting default stays off until the owner rules. Until then, fetched page copies outlast text and data mining retention, as they do today.
- `published` and `creator` from an agent can be wrong. The label makes that visible; nothing corrects it.
- `complete` leaves out optional kinds that this connection cannot produce, so an agent could call an upload complete while `diarization` is unavailable. The first line names every entry that is not `present`, and the real-model check in task 7.1 tests that agents repeat it.
- A legal-person cell with a missing upload label files uploads as `unlabelled` until the operator sets it. That is visible on every read and in `cellctl` status, and it deletes nothing.

## Migration

The packs and fields are additive. A rollback drops the new fields from replies. Sources keep their `acquisition` blocks, which an older release ignores.

## Decisions that stay with the owner

- Any retention default that deletes an original or stops keeping one, including whether fetched page copies and durable transcripts stay.
- Any widening of acquisition rights after a legal review.

## Deferred: share entry

This note records the design for sharing into Evermatter from a phone or a browser. It is not built here.

- A share enters the same intake as every other save. A shared address becomes `save_source(title, url)`; a shared file becomes an upload; shared text becomes `save_source(content=...)`.
- The first entry is a Web Share Target in the Cloud web app's manifest (`share_target`, a `POST` with `multipart/form-data` and the `title`, `text`, `url` and `files` parameters). Android and Chromium browsers that install web apps support it; Safari on iOS does not. The platform reach is checked on real devices before build.
- The web app shows the outcome line and the `connection` block of D5 before it saves, so the person sees "link only" before the save.
- An iOS share extension, a native app and a browser extension stay at design until the Cloud web app's owner and repository are named.
- Sharing into a chat app's agent already works through links and file handles, so it needs nothing here.
