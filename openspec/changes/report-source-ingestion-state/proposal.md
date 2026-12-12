# Proposal

## Why

An agent cannot tell what Evermatter holds for a Source, or what this connection can fetch and process. A `save_source` call answers with one outcome, such as `saved` or `saved_link_only`, and a media job reports its own state. No read joins them for one Source. A later session sees a link-only video, a Source with a transcript but no recording, and a fully processed upload as alike. An agent learns that a link is kept as a link only after it calls `save_source`.

Provenance is thin. A Source records no acquisition route, actor or time as fields. A text and data mining reservation is appended to `why_captured` as free text. An acquisition record expires after 30 days, so it cannot hold provenance. Nothing records the legal basis on which a copy is held, or how long the service may keep it.

## What Changes

- Each Source has an enrichment record. It holds one entry for each enrichment kind that applies to the Source: the original, the transcript, diarization, keyframes, OCR, embeddings, metadata, comments and audio. Each entry has a state from the closed set `present`, `pending`, `failed`, `refused` and `unavailable`, with a reason, a next action and its acquisition provenance.
- "Link only" and "transcript only, no recording" are visible states, and neither is ever `complete`. `complete` always counts the original and leaves out only optional kinds that this connection cannot produce. `settled` says that nothing more is coming. Every reply names each entry that is not `present`. Every typed reason for a blocked job maps to a state with that reason.
- Filing writes provenance onto the Source: the route, the time, the actor, the legal-basis label and the opt-out results. `present`, `refused` and `unavailable` come from that stored record and the derivatives filed with the Source. The service computes only the live states, from the job and upload records of that one Source.
- `inspect_memory(operation="sources.by_url")` becomes the state read. With `source`, it returns the full enrichment record of one Source. With `url`, each listed Source carries its stored record. With no argument, it returns the connection-wide capability listing, including the provider-integration rows.
- Every `sources.by_url` reply carries a `connection` block: the route that this connection takes for the address, and the enrichment kinds that it can produce. When the route depends on the response type, the block gives the outcome for each type. An agent learns before the save that a link would be kept as a link only.
- `save_source` takes an optional `wants` list of enrichment kinds. It queues an optional kind only when its engine is installed and the deployment's `on_request` setting allows it; that setting ships empty. Diarization goes through the existing per-file `diarize` choice instead. The reply states for each kind what happens and why.
- `save_source` takes agent-supplied `metadata`: the creator, the publication date and a description. The Source marks each field that the agent supplied, and every read labels it as supplied by the agent.
- A new `enrichments` vocabulary pack holds the enrichment kinds. A new `legal-bases` pack holds six labels: `owned-or-licensed`, `user-private-copy`, `tdm-temporary`, `derived`, `reference` and `personal-data-import`. Each label has one closed retention behaviour: `keep-original`, `delete-after-derivation` (with a receipt) or `reference-only`. A `declarable` attribute says which labels a person may declare.
- The intake route, the deployment column and the tenant's person kind set the label, from one table of every intake route. A personal server's own fetches for a natural-person owner are private copies; a Cloud cell's fetches are `tdm-temporary`. A route without a default reads `unlabelled`, never a guess. A legal-person tenant never receives `user-private-copy`; its person kind comes from its column. Nothing inspects a private upload or checks who owns it.
- These invariants hold:
  - no copy, fetch result or transcript is shared or deduplicated across tenants;
  - a takedown acts on one specific notice, without general inspection;
  - the `robots.txt`, TDMRep, `tdm-reservation` header and `tdm-reservation` meta tag results are stored as fields;
  - a reservation in a site's terms is honoured through a host row in `link-providers`;
  - on Cloud, the record, provenance, labels and acquisition requests stay inside the vault, and any job payload stored outside the cell is ciphertext;
  - a deletion receipt names the original by a keyed digest and states when backup copies expire;
  - every stored hash or signature carries its algorithm identifier.
- No shipped default deletes an original or stops keeping one. Each shipped label keeps today's retention until the owner rules on the proposed defaults.

Scale bound: a state read covers one Source. No read scans the vault, the job store or the upload store.

No model runs. The record and the labels are metadata that filing writes, so nothing here is optional or heavy. A read whose job or upload records cannot be read answers `unknown` and names the reason; it never guesses a state.

## Capabilities

### New Capabilities

- `source-ingestion-state`: the enrichment record, the provenance written at filing, the state read and the capability read through `sources.by_url`, the `wants` list and agent-supplied metadata.
- `source-legal-basis`: the legal-basis labels and their retention behaviours, how the route, the column and the tenant set a label, the takedown route, and the invariants on sharing, opt-out results, terms reservations and custody on Cloud.

### Modified Capabilities

None.

## Impact

- Code: `sources_by_url.py`, `link_acquisition.py` (opt-out results as fields, not `why_captured` text), `link_save.py`, `add.py` (provenance at filing), `media_jobs.py` and `upload_sessions.py` (reads by Source), `public_tools.py` (`wants`, `metadata`), new registry declarations for `enrichments` and `legal-bases`, and a `cellctl` operator command for takedown.
- Packs: new `enrichments.yaml` and `legal-bases.yaml`.
- Cloud: `cellctl` derives the tenant's person kind from its column, validates the upload label when the column changes, and never fails closed on reconcile.
- Tool text: the `save_source` description budget rises deliberately for `wants` and `metadata` (`tests/test_tool_schema_budget.py`).
- Order: this change builds on the outcomes of `acquire-sources-from-links`. The owners of link acquisition and of uploads receive the pull request when it opens.
