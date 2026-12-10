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
- A tool schema change, a host setting, an index or a migration. The only new stored state is one optional state compatibility ID (D11).

## Decisions

### D1. Bind the view on the request principal in the MCP wrapper

The MCP wrapper opens the per-call `request_scope` (`command_surface.py:1119-1140`, principal at `:1125`, scope at `:1138`). It reads `io.exomem/read_view` from the request metadata, as `mcp_idempotency_key` reads its key (`command_surface.py:1389-1404`). It binds the view through `RequestPrincipal.with_read_view()`, beside `with_purpose()` (`governance/principal.py:170-174`), in the same scope. Every leaf under that scope then decides against one principal.

An unknown kind, a reserved kind or a value that is not a non-empty string refuses with `READ_VIEW_UNKNOWN` before the leaf runs.

An operation accepts a view only when it declares the `read_views` feature (D8). The declaration is per door operation, not per grouped command. `inspect_memory` and `manage_memory` each carry many operations, named `<area>.<action>` (`public_surface.py:1-11, 38, 62-69`). The wrapper refuses the key on any other operation with `READ_VIEW_UNSUPPORTED`, before the leaf runs.

- A read declares the feature when it has its D10 sample. This covers each typed read tool, `recall_context` and the `inspect_memory` operations.
- A write declares the feature only when it applies both D6 checks and has its D10 write sample. Today `create_note`, `edit_note` and `supersede_note` qualify.
- The guarded unit door operations of issue #3970 qualify under the same rule when they ship. They need no change to this design.
- `govern_memory`, `maintain_memory` and `capture_source` change policy, maintain the vault or capture Sources, so no view check applies. They refuse under a view.

Every other operation refuses under a view until its author declares the feature, applies the checks and adds the sample.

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

### D4. The view joins the connector ceiling through one accessor

Today the ceiling is a set of denied scopes. `permits_scopes(denied, scopes)` admits a scope set that shares no denied scope (`governance/connector_boundary.py:560-562`). Each reader builds that set itself: it calls `snapshot(root, compiled)` and then `denied_scopes(who)`.

The ceiling becomes one value that holds the denied scopes and, under a view, the required view scope. One accessor in `connector_boundary` returns it for a principal. `denied_scopes` becomes private to that accessor, so a new reader cannot build a ceiling without the view.

1. `permits_scopes` also requires the view scope in the page's scope set.
2. `_ceiling_gate` admits on an empty ceiling only when no view is bound (`:463-468`).
3. `unrestricted` and `release_view` return false under a view, also when no connector configuration exists (`:305-308, 341-346`). `egress.unrestricted_content_access` follows (`governance/egress.py:2214-2217`).
4. `cache_identity`, `ceiling_identity` and `admission_identity` include the view (`:301-338`). Every verdict and result cache keyed on them splits by view.

`write_ceiling` reads the accessor without the view, because D6's first check is the caller's write ceiling without the view. D6's second check applies the view scope.

At `da992393af`, these readers build a ceiling and move to the accessor:

- inside `connector_boundary`: the identities (`:321, 338`), `unrestricted` (`:344`), `decide_scopes` (`:365-381`), `permits` (`:420`), `permits_filter` (`:446`), `_scope_sets_filter` (`:492`) and `write_ceiling` (`:615`);
- structured collection rows, through `decide_scopes` (`collection_store/governance.py:1999-2012, 3287`);
- `governance/egress.py:3161-3162` and `:10349-10359`;
- `vocabulary_auxiliaries.py:424-425`.

Three more readers test only whether a connector configuration exists: `state_migration.py:877` and `vault_portability.py:1196, 1261`. They serve maintenance and portability commands, which refuse under a view (D1).

In store mode, `release_basis` takes `filtering` from `restricted_release_filter` and `denied` from `admission_identity` (`governance/egress.py:9604-9668`). `scope_set_level` calls `permits_scopes` (`:9733-9741`). The admitted view fills `LEVEL_FULL` for a caller that does not filter (`governance/admitted_view.py:150-155`), and its kept cuts key on the view's values (`:71-76`). With the ceiling value above, a caller under a view filters, so the store path needs no separate branch. In file mode, `file_mode_restricted_caller` reads `unrestricted` and `unrestricted_content_access` (`governance/egress.py:9815-9831`), so it routes a view caller to the restricted path.

The implementer audits every owner fast path that decides disclosure. At `da992393af`, `git grep` finds 36 references to `unrestricted_content_access` in 18 files, and 28 lines in 20 files that compare an audience with `OWNER_AUDIENCE`.

A caller under a view is a filtering caller, the owner included. In store mode it therefore takes the effects that the kernel names for a filtering caller (`openspec/specs/governance-kernel/spec.md:1294`). Two matter to a service caller:

- A page with a pending derivation is absent until the pass derives it (`:1322-1336`). A note that the caller has just written can be absent from its next search.
- A whole-vault maintenance mode receives the owner-only refusal (`:1352`). D1 already refuses maintenance under a view.

### D5. Enforcement on each read path

Owner memory alone would need only `find`'s `admit_path`, because the owner may read every page without a view. The floor still covers every path. It is built for the member and public-knowledge views that come next, where one missed path leaks.

| Path | Where the view applies, before ranking or release |
|---|---|
| `read_memory`: page, `unit_ref`, history, `follow_corrections` | Terminal release through `egress.content_permits` (`governance/egress.py:2306`). History entries pass `compiled_history._admitted_entry` (`compiled_history.py:468`). An outside page refuses as a missing page. |
| `search_memory`, `ask_memory` | `caller_admission`, then `admitted_paths`, before the lanes and the corpus statistics (`find.py:765-786, 1677-1689`). The vector `_top_admitted` (`embedding_index.py:1137`), the unit lane (`:3880-3910`) and relation filters with `keep=admit_path` (`find.py:2269`). |
| Passage search | Refuses under any view with `PASSAGE_AUTHORITY_REQUIRED`, because it requires whole-namespace authority (`passage_evidence.py:506-517`). |
| `recall_context`, `activate_context` | `activation.py:82`, `context_views.py:315`, `context_pack.py:1367`. A shared derived item, such as a map, a profile, a brief or a `user_summary` count, is served only when every contributing page is admitted. |
| Structured collection rows | `_scopes_decision` through `decide_scopes` (`collection_store/governance.py:1999-2012`). |
| Walks: `browse_memory`, `viewer_map`, `connect_memory`, listings | `release_walk_filter` and the cut release filter (`governance/egress.py:9297`, `list_directory.py:194`, `overview.py:137, 454`). Counts cover the admitted walk only. |
| Pointers | The reference gate (`governance/egress.py:9277`) strips links, relation targets, `superseded_by`, citations and sources that name outside pages. A rank feature that reads another page reads admitted pages only, or stays off under a view. |
| Continuations | The token binds its view. The context-view binding digest includes it (`context_views.py:318`), and so do the encode and the check (`record_formats.py:4247-4376`). A token under another view, or under none, refuses as an invalid token. |

### D6. A view only narrows writes

A view never admits a write that the same caller could not make without the view. Under a view, a write must pass two checks:

1. The write ceiling that the caller has without the view admits it. For an owner with no connector restriction, `write_ceiling` returns none (`governance/connector_boundary.py:600-625`), so the owner passes. A restricted writer still creates only in a capture folder (`_target_admitted`, `:664-667`).
2. The resulting page belongs to the view scope. The kernel decides it from the proposed page alone.

A write that passes the first check and fails the second refuses with `READ_VIEW_WRITE_OUTSIDE`. A write that fails the first check keeps its existing refusal. A target that exists outside the view keeps the existing answer, `WRITE_REFUSED: target is unavailable` (`cli_ops.py:304-307`), so a write never reveals an outside page.

### D7. Refusal codes

The four codes go through the one status map (`cli_ops.http_status_for`, `cli_ops.py:628-638`) and the coded-refusal path (`public_refusal`, `cli_ops.py:600-613`). Each takes the default status, 400.

- `READ_VIEW_UNKNOWN`: the value is not a served kind.
- `READ_VIEW_UNDECLARED`: no scope serves the kind. The cell never answers an empty result instead, because a caller cannot tell an empty view from an undeclared one.
- `READ_VIEW_WRITE_OUTSIDE`: see D6.
- `READ_VIEW_UNSUPPORTED`: the command does not declare `read_views` (D1).

### D8. The reply echoes the view, and discovery lists the kinds

Each successful reply under a view carries `io.exomem/read_view` in the result `_meta`. Result `_meta` keeps every tool output schema unchanged. The page budget reserves its bytes, as it reserves the SDK's server stamp (`record_page.py:60-72`).

The service contract builds its features from command declarations (`cell_identity.py:45-59`, key at `capabilities.py:16`). The operations that D1 names declare the feature `read_views`. The contract adds a `read_views` list of the kinds that the release serves.

A caller that needs a view requires the feature when it opens a session. It treats a reply without the matching echo as unconfirmed and does not use it. This guards against a release that ignores the key (D1).

### D9. A narrow view reads only its own vector rows

On a `service-v1` cell, `_disk_score` reads every chunk row for each query (`embedding_index.py:3563-3576`; the scan at `:3656-3658`). It admits row by row in each block (`:3686`). A view of a few hundred notes would still cost a full-table scan.

Under a named bound of admitted pages, the vector lane reads only the admitted rows. It reads them through the primary key `chunks(file_path, chunk_idx)` (`:1327-1334`). The unit lane reads through `semantic_unit_vectors(parent_path, unit_key)` (`:1359-1374`). The results equal the full scan's results for the same admitted set, ties included. A timing task sets the bound. No new index is needed.

### D10. The proof is a differential test through the MCP door

The test extends the store visibility parity harness. It reuses the registry inventory (`READ_INVOCATIONS` and `SAMPLES`, `tests/test_vault_store_read_surface.py:72-75, 349-395`) and the delete-and-compare step (`tests/test_vault_store_visibility_parity.py:306-352`). A new read without a sample therefore fails the run, as today.

The view arm differs in three ways:

1. It calls a started server through an MCP client session, with the key in the request metadata. `tests/test_membench_tool_selection_canonical.py:467-509` shows the session pattern.
2. Its fixture holds owner-memory notes, compiled notes, captured Sources with passages and structured collection rows. Some collection rows lie outside the view. Relations, supersession and links cross the view boundary. Each outside page and row carries a unique canary in its title, body, tags and slug.
3. Its arguments are hostile. They include outside canaries as queries, outside paths, unit refs, `relation_of` values, anchors and tags of outside pages. They also include a continuation token minted without the view.

Each write operation that declares `read_views` has a write sample in the same run. The sample sends the write under the view with an outside target and with a result outside the scope. It checks the D6 refusals, and that the outside-target refusal equals a missing target's refusal. A declared write without a sample fails the run, as a read does.

Equality with the reduced vault proves that outside pages were never ranked. It fails when outside pages move corpus statistics, graph features or counts. As for any filtering caller, the only allowed differences are the kernel's named effects and exceptions (`openspec/specs/governance-kernel/spec.md:1294`).

### D11. A declared view records a state floor

An older release does not know `serves_view`. Its policy compile refuses the field with `unknown_field` (`governance/policy.py:222-232`). A cold start then serves the blocked floor (`:973-978, 1252-1263`). The declaration therefore records one optional state compatibility ID, `read-views-v1`, beside the existing ones (`state_migration.py:45-66`).

1. The policy commit (`governance/tool.py:4971`) records the ID through `_record_optional` before it commits a policy with a `serves_view` scope (`state_migration.py:512-531`).
2. The policy commit drops the ID after it commits a policy with no `serves_view` scope left.
3. The ID joins the closed optional catalog and the runtime's supported list (`state_migration.py:62-66, 266-277`).

The order follows the vault-store activation (`state_migration.py:436-439`). A crash between the record and the commit leaves the ID without a scope. That keeps the floor only, and the next policy commit drops the ID. The commit runs in a serving process, so it passes a lock timeout, as the held-upload cancellation does (`state_migration.py:497-509`). A vault without complete state refuses the declaration, because `_record_optional` requires complete state (`:366-379`).

An older release reads the ID as unknown. Its service start refuses the vault before any policy compile (`state_migration.py:292-312`, `service_manager.py:1793-1800`). So a withdrawal below this release fails readiness on a declaring cell. cellctl restores the cell from its restore point, and the rollout pauses (`docs/runbooks/cloud-platform-deploy.md:1085-1096`). Only a cell that declares a serving scope gets this floor. Every other cell withdraws as before, so the release needs no fleet barrier.

## Risks / Trade-offs

- An owner fast path or a cache that skips the ceiling serves outside material. → The D4 audit and the D10 test, which covers every registered read.
- With no connector configuration, `unrestricted` returns true today. → D4 makes the view independent of a connector snapshot.
- A memory note filed outside the scope is invisible to the view: a miss, not a leak. → D6 keeps writes under the view inside the scope.
- A release before this change ignores the key and answers a full read. → The caller requires the feature and checks the echo (D8).
- The declared scope makes an empty policy non-empty for every caller. → Migration step 2 and the user note state the effects.
- A release before this change cannot compile a policy that names `serves_view`. → The declaration records a state floor (D11). An older release refuses to start on that cell, and cellctl restores it.
- Under a view, shared derived items with an outside contributor are withheld. A recall under a view can carry less context. → Accepted: a partial derived item would leak outside content.
- Admission adds one membership test per page. → It is memoized per request and by policy fingerprint.

## Migration Plan

1. Release the change. A call without the key behaves as before.
2. The owner declares one scope with `serves_view: owner_memory` through `govern_memory` propose and commit. On a vault with no governance policy, this scope makes the policy non-empty for every caller. The `empty` fast paths stop (`governance/policy.py:356-358`). A caller that does not resolve is refused (`collection_store/governance.py:1981-1982`). A non-owner connector becomes a restricted writer, which creates only in a capture folder (`governance/connector_boundary.py:600-616`).
3. The service caller requires the `read_views` feature, sends the key, and checks the echo.

Rollback of the caller: the caller stops sending the key. No stored data changes.

Rollback of the release: an older release does not know `serves_view`. It refuses the policy compile with `unknown_field` (`governance/policy.py:222-232`). A running process keeps its last good policy. A cold start serves the blocked floor, which refuses every governed read (`governance/policy.py:973-978, 1252-1263`). D11 prevents that: a declaring cell records a state floor, so an older release refuses to start it, and cellctl restores the cell. To withdraw such a cell below this release, the owner first removes the last `serves_view` scope with this release. That commit drops the floor. The runbook lists the floor beside the others (`docs/runbooks/cloud-platform-deploy.md:1085-1096`).

## Open Questions

- Deferred to Stage 2 of `add-service-cell-contract`: whether the tenant's grant must name the view for a service principal (that change's D6, design.md:206-223). Until then any principal may select `owner_memory`, because the view only removes material.
