# Design

## Context

See proposal.md for the need. Paths are relative to `src/evermatter/` unless they start with `tests/` or `openspec/`. Line numbers are at `da992393af`.

The kernel already has one per-request content floor that runs before ranking: the connector ceiling.

- `find.caller_admission` builds the admitted set before the ranking lanes and the corpus statistics (`find.py:765-786, 1677-1689, 1889-1891`).
- The vector top-k admits row by row inside selection (`embedding_index.py:1137-1167`). The unit lane admits units by parent page (`embedding_index.py:3880-3910`).
- Activation and context views read the same floors (`activation.py:82`, `context_views.py:315`, `context_pack.py:1367`).
- Walks count admitted pages only (`governance/egress.py:9297`, and the N1c note at `:9310-9325`).
- The floors "cannot be widened by owner status or grants" (`governance/egress.py:2266-2269`).

The ceiling is empty for an owner with no connector entry, and an empty ceiling admits every page (`governance/connector_boundary.py:463-468`). `unrestricted` returns true when no connector configuration exists (`:341-346`). The release default is open, and `default_deny` never applies to the owner (`governance/decisions.py:10-15`).

The governance kernel already states the rule that this change extends (`openspec/specs/governance-kernel/spec.md:1292`). A restricted read equals the read of the vault without the pages withheld from the reader. The store visibility parity harness proves it for each registered read (`tests/test_vault_store_visibility_parity.py:306`).

## Goals / Non-Goals

**Goals:**

- A service caller selects an owner-memory view for one call.
- Every read path ranks, counts, releases and points at admitted pages only.
- The owner's policy decides which pages are owner memory.
- One registry-driven differential test proves the result for every read, present and future.

**Non-Goals:**

- The member view. The member comes only from a gateway-verified subject assertion (`add-service-cell-contract` D7, design.md:225-246). It ships as the read side of that change's Stage 3 (design.md:364), with two subjects added to the test of D10 below.
- The public-knowledge view. Its eligibility must be positive, so a misfiled page never becomes public.
- A view field on REST or on the service profile's typed operations. Stage 1 of `add-service-cell-contract` adds it there.
- A tool schema change, a host setting, stored state, an index or a migration.

## Decisions

### D1. Bind the view on the request principal in the MCP wrapper

The MCP wrapper opens the per-call `request_scope` (`command_surface.py:1119-1140`, principal at `:1125`, scope at `:1138`). It reads `io.exomem/read_view` from the request metadata, as `mcp_idempotency_key` reads its key (`command_surface.py:1389-1404`). It binds the view through `RequestPrincipal.with_read_view()`, beside `with_purpose()` (`governance/principal.py:170-174`), in the same scope. Every leaf under that scope then decides against one principal.

An unknown kind, a reserved kind or a value that is not a non-empty string refuses with `READ_VIEW_UNKNOWN` before the leaf runs.

Today only `mcp_idempotency_key` reads request metadata, and it reads only its own key (`command_surface.py:1398-1404`). A release before this change therefore ignores the view key and answers a full owner read. D8 gives the caller the means to detect that.

### D2. A metadata key, not a tool argument

The key leaves every agent tool schema unchanged. Rejected options:

- A `view` argument on each tool. It changes the agent tool schemas, and it must reach every leaf. One forgotten leaf leaks.
- One credential for each view. It removes per-call selection and multiplies rotation.
- Views as caller-named scope lists. A caller could compose its own view. The owner's policy should decide what owner memory is.
- The caller filters a full owner read. The outside pages were already ranked and counted.
- A separate vault for each view. It doubles custody, and memory can no longer relate to knowledge.

This follows two rows of the "Pick by problem" table that `add-service-cell-contract` quotes from the engineering primary-source roster (design.md:101-105). "Untrusted content can influence an outbound action": the policy decides what data flows, not the caller. "The model keeps misusing a tool/MCP surface": the agent tool schemas stay unchanged.

### D3. One governance scope declares the view's membership

A scope gains one optional field, `serves_view`, beside the closed scope fields (`governance/policy.py:135-146`). The policy compile refuses a policy in which two scopes serve one kind. The scope's selectors (paths, projects, tags, types, classes and refs) decide membership, as for any scope (`governance/membership.py:1-9`). A policy edit changes membership on the next read through the fingerprint memo.

C4: the view kinds are protocol tokens that the service contract fixes, like the service feature names (`cell_identity.py:52`). They are not a content category set, so they do not belong in a vocabulary registry. What a vault counts as owner memory is data: the scope's selectors.

### D4. The view joins the connector ceiling

Today the ceiling is a set of denied scopes. `permits_scopes(denied, scopes)` admits a scope set that shares no denied scope (`governance/connector_boundary.py:560-562`).

The ceiling becomes one value that holds the denied scopes and, under a view, the required view scope:

1. `permits_scopes` also requires the view scope in the page's scope set.
2. `_ceiling_gate` admits on an empty ceiling only when no view is bound (`:463-468`).
3. `unrestricted` and `release_view` return false under a view, also when no connector configuration exists (`:305-308, 341-346`). `egress.unrestricted_content_access` follows (`governance/egress.py:2214-2217`).
4. `cache_identity`, `ceiling_identity` and `admission_identity` include the view (`:301-338`). Every verdict and result cache keyed on them splits by view.

In store mode, `release_basis` takes `filtering` from `restricted_release_filter` and `denied` from `admission_identity` (`governance/egress.py:9604-9668`). `scope_set_level` calls `permits_scopes` (`:9733-9741`). The admitted view fills `LEVEL_FULL` for a caller that does not filter (`governance/admitted_view.py:150-155`), and its kept cuts key on the view's values (`:71-76`). With the ceiling value above, a caller under a view filters, so the store path needs no separate branch. In file mode, `file_mode_restricted_caller` reads `unrestricted` and `unrestricted_content_access` (`governance/egress.py:9815-9831`), so it routes a view caller to the restricted path.

The implementer audits every owner fast path that decides disclosure. At `da992393af`, `git grep` finds 36 references to `unrestricted_content_access` in 18 files, and 28 lines in 20 files that compare an audience with `OWNER_AUDIENCE`.

### D5. Enforcement on each read path

| Path | Where the view applies, before ranking or release |
|---|---|
| `read_memory`: page, `unit_ref`, history, `follow_corrections` | Terminal release through `egress.content_permits` (`governance/egress.py:2306`). History entries pass `compiled_history._admitted_entry` (`compiled_history.py:468`). An outside page refuses as a missing page. |
| `search_memory`, `ask_memory` | `caller_admission`, then `admitted_paths`, before the lanes and the corpus statistics (`find.py:765-786, 1677-1689`). The vector `_top_admitted` (`embedding_index.py:1137`), the unit lane (`:3880-3910`) and relation filters with `keep=admit_path` (`find.py:2269`). |
| Passage search | Refuses under any view with `PASSAGE_AUTHORITY_REQUIRED`, because it requires whole-namespace authority (`passage_evidence.py:506-517`). |
| `recall_context`, `activate_context` | `activation.py:82`, `context_views.py:315`, `context_pack.py:1367`. A shared derived item, such as a map, a profile, a brief or a `user_summary` count, is served only when every contributing page is admitted. |
| Walks: `browse_memory`, `viewer_map`, `connect_memory`, listings | `release_walk_filter` and the cut release filter (`governance/egress.py:9297`, `list_directory.py:194`, `overview.py:137, 454`). Counts cover the admitted walk only. |
| Pointers | The reference gate (`governance/egress.py:9277`) strips links, relation targets, `superseded_by`, citations and sources that name outside pages. A rank feature that reads another page reads admitted pages only, or stays off under a view. |
| Continuations | The token binds its view. The context-view binding digest includes it (`context_views.py:318`), and so do the encode and the check (`record_formats.py:4247-4376`). A token under another view, or under none, refuses as an invalid token. |

### D6. Writes under a view stay in the view scope

`write_ceiling` returns no ceiling for an owner with no connector restriction (`governance/connector_boundary.py:600-625`). Under a view it returns a ceiling whose writable scope is the view scope, intersected with the connector's writable scopes when a connector entry exists.

Today a restricted writer creates only in a capture folder (`_target_admitted`, `:664-667`). Under a view, a create is also admitted when the proposed page belongs to the view scope. A write whose resulting page falls outside the view scope refuses with `READ_VIEW_WRITE_OUTSIDE`. The kernel decides it from the proposed page alone. A target that exists outside the view keeps the existing answer, `WRITE_REFUSED: target is unavailable` (`cli_ops.py:304-307`), so a write never reveals an outside page.

### D7. Refusal codes

The three codes go through the one status map (`cli_ops.http_status_for`, `cli_ops.py:628-638`) and the coded-refusal path (`public_refusal`, `cli_ops.py:600-613`). Each takes the default status, 400.

- `READ_VIEW_UNKNOWN`: the value is not a served kind.
- `READ_VIEW_UNDECLARED`: no scope serves the kind. The cell never answers an empty result instead, because a caller cannot tell an empty view from an undeclared one.
- `READ_VIEW_WRITE_OUTSIDE`: see D6.

### D8. The reply echoes the view, and discovery lists the kinds

Each successful reply under a view carries `io.exomem/read_view` in the result `_meta`. Result `_meta` keeps every tool output schema unchanged. The page budget reserves its bytes, as it reserves the SDK's server stamp (`record_page.py:60-72`).

The service contract builds its features from command declarations (`cell_identity.py:45-59`, key at `capabilities.py:16`). The read commands declare the feature `read_views`. The contract adds a `read_views` list of the kinds that the release serves.

A caller that needs a view requires the feature when it opens a session. It treats a reply without the matching echo as unconfirmed and does not use it. This guards against a release that ignores the key (D1).

### D9. A narrow view reads only its own vector rows

On a `service-v1` cell, `_disk_score` reads every chunk row for each query (`embedding_index.py:3563-3576`; the scan at `:3656-3658`). It admits row by row in each block (`:3686`). A view of a few hundred notes would still cost a full-table scan.

Under a named bound of admitted pages, the vector lane reads only the admitted rows. It reads them through the primary key `chunks(file_path, chunk_idx)` (`:1327-1334`). The unit lane reads through `semantic_unit_vectors(parent_path, unit_key)` (`:1359-1374`). The results equal the full scan's results for the same admitted set, ties included. A timing task sets the bound. No new index is needed.

### D10. The proof is a differential test through the MCP door

The test extends the store visibility parity harness. It reuses the registry inventory (`READ_INVOCATIONS` and `SAMPLES`, `tests/test_vault_store_read_surface.py:72-75, 349-395`) and the delete-and-compare step (`tests/test_vault_store_visibility_parity.py:306-352`). A new read without a sample therefore fails the run, as today.

The view arm differs in three ways:

1. It calls a started server through an MCP client session, with the key in the request metadata. `tests/test_membench_tool_selection_canonical.py:467-509` shows the session pattern.
2. Its fixture holds owner-memory notes, compiled notes and captured Sources with passages. Relations, supersession and links cross the view boundary. Each outside page carries a unique canary in its title, body, tags and slug.
3. Its arguments are hostile. They include outside canaries as queries, outside paths, unit refs, `relation_of` values, anchors and tags of outside pages. They also include a continuation token minted without the view.

Equality with the reduced vault proves that outside pages were never ranked. It fails when outside pages move corpus statistics, graph features or counts.

## Risks / Trade-offs

- An owner fast path or a cache that skips the ceiling serves outside material. → The D4 audit and the D10 test, which covers every registered read.
- With no connector configuration, `unrestricted` returns true today. → D4 makes the view independent of a connector snapshot.
- A memory note filed outside the scope is invisible to the view: a miss, not a leak. → D6 keeps writes under the view inside the scope.
- A release before this change ignores the key and answers a full read. → The caller requires the feature and checks the echo (D8).
- Under a view, shared derived items with an outside contributor are withheld. A recall under a view can carry less context. → Accepted: a partial derived item would leak outside content.
- Admission adds one membership test per page. → It is memoized per request and by policy fingerprint.

## Migration Plan

1. Release the change. A call without the key behaves as before.
2. The owner declares one scope with `serves_view: owner_memory` through `govern_memory` propose and commit.
3. The service caller requires the `read_views` feature, sends the key, and checks the echo.

Rollback: the caller stops sending the key. No stored data changes.

## Open Questions

- Deferred to Stage 2 of `add-service-cell-contract`: whether the tenant's grant must name the view for a service principal (that change's D6, design.md:206-223). Until then any principal may select `owner_memory`, because the view only removes material.
