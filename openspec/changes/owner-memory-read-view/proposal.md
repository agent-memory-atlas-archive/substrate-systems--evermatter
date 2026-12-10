## Why

A service caller can keep an owner's memory notes and the owner's knowledge in one vault. It then needs to rank memory notes without ranking, counting or citing anything else. No read can take such a narrower view today.

- The owner bearer reads the whole vault. An owner with no connector restriction passes every content floor (`governance/connector_boundary.py:341-346`, `governance/egress.py:2214-2217`).
- `search_memory`, `recall_context` and `read_memory` take `purpose`, and their `scope` selects only `vault` or `kb` (`docs/capabilities.md:95-97`).
- A caller that filters a full read afterwards is too late. The other pages were already ranked, counted and used in corpus statistics.

The connector ceiling already gives every read path one content floor that applies before ranking (`find.py:1677-1689`). This change adds a read view to that floor.

## What Changes

- **A read view for each call.** An MCP tool call selects a read view with the request metadata key `io.exomem/read_view`. The key uses the channel of `io.exomem/idempotency_key` (`command_surface.py:48, 1389-1404`).
- **A closed set of view kinds.** The contract fixes three kinds: `owner_memory`, `member` and `public_knowledge`. This change serves `owner_memory`. A call that names a kind the cell does not serve refuses with `READ_VIEW_UNKNOWN`.
- **Membership is policy data.** One governance scope declares `serves_view: owner_memory`. Its selectors decide which pages the view admits. A read under a view that no scope serves refuses with `READ_VIEW_UNDECLARED`.
- **The kernel enforces the view before ranking.** The view joins the connector ceiling, so every read path applies it before ranking, counting and release. The view also binds the owner and a vault with no connector configuration.
- **Outside pages are absent.** A read under a view answers as the same read of the vault without the pages outside the view. An outside path refuses as a missing path.
- **Writes stay inside the view.** A view only narrows writes. A write under a view must be one that the caller could make without the view, and its page must lie in the view scope.
- **Other operations refuse under a view.** The view is declared per door operation. A write accepts it only when it applies both write checks and has its sample in the differential run. Today the typed note writes qualify. `govern_memory`, `maintain_memory`, `capture_source` and every other operation refuse with `READ_VIEW_UNSUPPORTED`.
- **Echo and discovery.** Each reply under a view carries the view in the result `_meta`. The service contract lists the `read_views` feature and the kinds that the cell serves.
- **A narrow view reads only its own vectors.** On a `service-v1` cell, a search with a small admitted set reads only the admitted vector rows. It reads them by primary key.
- **Default-off and soft-fail.** Nothing changes until the owner declares a serving scope. A read narrows only when a caller sends the key. A refused view never falls back to a full read. To roll back, a caller stops sending the key. The capability runs no model.
- **The declaration has effects for every caller.** On a vault with no governance policy, the declared scope makes the policy non-empty. Non-owner connectors then become restricted writers. An older release cannot compile the scope field. So a declaring cell records an optional state compatibility ID, and an older release refuses to start that cell. Cells that declare no scope keep no floor.
- Add a user note.

Not in this change:

- The member view. It is the read side of `add-service-cell-contract` Stage 3, because the member comes only from a gateway-verified subject assertion (that change's design.md:225-246, 364).
- The public-knowledge view.
- A typed view field on the service profile's operations (Stage 1 of the same change).

## Capabilities

### New Capabilities

- `read-views`: the per-call read view and its declaration in governance policy. It also covers enforcement on every read path, the write rule, the echo, discovery, the narrow vector read and the differential proof.

## Impact

- `governance/principal.py` and `command_surface.py`: the MCP wrapper reads the key and binds the view on the request principal.
- `governance/policy.py`: one new closed scope field, `serves_view`.
- `governance/connector_boundary.py`, `governance/egress.py` and `governance/admitted_view.py`: the ceiling carries the view scope, and every admission and cache identity includes it.
- Read leaves that release, walk or point at pages: no new seam. Each one already reads the ceiling. The audit covers every owner fast path.
- `embedding_index.py`: the narrow vector read.
- `cell_identity.py`: the feature and the served kinds in the service contract.
- `cli_ops.py`: four refusal codes.
- `state_migration.py`: one optional state compatibility ID, recorded with the first serving scope and dropped with the last.
- `docs/runbooks/cloud-platform-deploy.md`: the new floor in the state-floor list.
- Tests: the store visibility parity harness gains a view arm through the MCP door.
- Cost: admission tests one scope membership per page. The result is memoized per request and by policy fingerprint (`governance/membership.py:1-9`). The change adds no index or migration. Its only stored state is the compatibility ID.
