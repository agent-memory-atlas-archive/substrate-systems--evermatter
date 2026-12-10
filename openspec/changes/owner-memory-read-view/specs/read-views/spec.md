## ADDED Requirements

### Requirement: A call selects a read view through request metadata

An MCP tool call SHALL select a read view only through the request metadata key `io.exomem/read_view`. The contract SHALL fix a closed set of view kinds: `owner_memory`, `member` and `public_knowledge`. The service SHALL serve `owner_memory`. The service SHALL refuse a value that is not a kind it serves with `READ_VIEW_UNKNOWN`, before the leaf runs. A call without the key SHALL bind no view and SHALL behave as it did before this capability. No tool input or output schema SHALL change.

#### Scenario: A call without the key binds no view

- **WHEN** a caller sends `search_memory` without `io.exomem/read_view`
- **THEN** the service binds no view
- **AND** the read admits pages through the caller's existing floors only

#### Scenario: A reserved kind refuses before the leaf runs

- **WHEN** a caller sends a read with `io.exomem/read_view` set to `member`
- **THEN** the service refuses with `READ_VIEW_UNKNOWN`
- **AND** the leaf does not run

#### Scenario: A malformed value refuses

- **WHEN** a caller sends `io.exomem/read_view` as an empty string, a list or an unknown word
- **THEN** the service refuses with `READ_VIEW_UNKNOWN`

### Requirement: One policy scope declares what the owner-memory view admits

The owner-memory view SHALL admit a page only when two conditions hold. The page belongs to the scope whose `serves_view` field is `owner_memory`. The caller's other floors admit the page. The scope's selectors SHALL decide its membership, as for every scope. The policy compile SHALL refuse a policy in which two scopes serve one kind. A policy edit SHALL change the view's membership on the next read.

#### Scenario: Two scopes serve one kind

- **WHEN** the owner proposes a policy in which two scopes declare `serves_view: owner_memory`
- **THEN** the policy compile refuses the proposal

#### Scenario: A memory note filed outside the scope is a miss

- **WHEN** the owner files a memory note at a path that the view scope's selectors do not match
- **THEN** a read under `owner_memory` does not return the note
- **AND** a read without a view returns it as before

#### Scenario: A policy edit moves a page into the view

- **WHEN** the owner commits a policy edit that adds a folder to the view scope's paths
- **THEN** the next read under `owner_memory` admits the pages of that folder

#### Scenario: The declared scope makes an empty policy non-empty

- **WHEN** the owner declares the view scope on a vault that had no governance policy
- **AND** a non-owner connector then creates a page outside a capture folder
- **THEN** the service refuses the create, as for any restricted writer

### Requirement: A view that no scope serves refuses

A read under a kind that no scope serves SHALL refuse with `READ_VIEW_UNDECLARED`. The service SHALL NOT answer it with an empty result, because a caller cannot tell an empty view from an undeclared one.

#### Scenario: No scope serves the view

- **WHEN** the policy holds no scope with `serves_view: owner_memory`
- **AND** a caller sends `search_memory` under `owner_memory`
- **THEN** the service refuses with `READ_VIEW_UNDECLARED`

### Requirement: An operation that does not accept a view refuses under one

Each door operation and typed tool SHALL declare `read_views` on its own, not through its grouped command. An operation SHALL accept the key only when it declares the feature. Under a view, any other operation SHALL refuse with `READ_VIEW_UNSUPPORTED`, before the leaf runs. A write SHALL declare it only when it applies both write checks and has a write sample in the differential run. `govern_memory`, `maintain_memory` and `capture_source` SHALL NOT declare it.

#### Scenario: A policy change under a view

- **WHEN** a caller sends `govern_memory` with `io.exomem/read_view` set to `owner_memory`
- **THEN** the service refuses with `READ_VIEW_UNSUPPORTED`
- **AND** the policy does not change

#### Scenario: Another write operation under a view

- **WHEN** a caller sends a `manage_memory` file move under `owner_memory`
- **THEN** the service refuses with `READ_VIEW_UNSUPPORTED`
- **AND** no file moves

#### Scenario: A write declares the feature without its sample

- **WHEN** a write operation declares `read_views`
- **AND** the differential run holds no write sample for it
- **THEN** the run fails before any comparison

#### Scenario: Maintenance and capture under a view

- **WHEN** a caller sends `maintain_memory` or `capture_source` under `owner_memory`
- **THEN** the service refuses with `READ_VIEW_UNSUPPORTED`
- **AND** the leaf does not run

### Requirement: A view narrows every caller, the owner included

A view SHALL narrow every caller, the owner included. No owner fast path, unrestricted check, empty connector ceiling or missing connector configuration SHALL release, rank or count a page outside the view. Under a view, the admitted pages SHALL be the pages that both the view and the caller's other floors admit. Every reader that builds a connector ceiling SHALL build it through one accessor that carries the view.

#### Scenario: The owner with no connector configuration

- **WHEN** the owner's bearer calls `search_memory` under `owner_memory` on a vault with no connector configuration
- **AND** the query is the unique title of a page outside the view
- **THEN** the reply holds no hit for that page

#### Scenario: A connector restriction and a view combine

- **WHEN** a caller whose connector entry denies a scope calls a read under `owner_memory`
- **AND** a page belongs to both the view scope and the denied scope
- **THEN** the read does not admit that page

#### Scenario: A structured collection row outside the view

- **WHEN** the owner reads a structured collection under `owner_memory`
- **AND** a row of the collection lies outside the view scope
- **THEN** the reply holds no trace of that row

### Requirement: In store mode a caller under a view is a filtering caller

In store mode, a caller under a view SHALL be a filtering caller, the owner included. It SHALL take every effect and exception that the kernel names for one.

#### Scenario: A just-written note waits for its derivation

- **WHEN** in store mode the owner creates a note in the view scope under `owner_memory`
- **AND** the note's derivation is still pending
- **THEN** a search under `owner_memory` does not return the note until the pass derives it

### Requirement: Search and recall rank only admitted pages

Under a view, `search_memory`, `ask_memory`, `recall_context` and `activate_context` SHALL build the admitted set before ranking. Lexical statistics, vector selection, unit selection, relation filters and every rank feature that reads another page SHALL read admitted pages only. A shared derived item is a map, a profile, a brief or a `user_summary` count. The service SHALL serve one only when every page that contributed to it is admitted.

#### Scenario: An outside page does not move a score

- **WHEN** a caller searches under `owner_memory` for a term that outside pages hold many times
- **THEN** the scores and the order of the hits equal those of the same search on the vault without the outside pages

#### Scenario: A derived item with an outside contributor is withheld

- **WHEN** a recall under `owner_memory` would serve a profile built from a memory note and an outside page
- **THEN** the reply does not carry that profile

### Requirement: Passage search refuses under any view

Passage search requires whole-namespace authority. Under any view, the service SHALL refuse a passage search with `PASSAGE_AUTHORITY_REQUIRED`.

#### Scenario: A passage search under the owner-memory view

- **WHEN** a caller sends a passage search under `owner_memory`
- **THEN** the service refuses with `PASSAGE_AUTHORITY_REQUIRED`

### Requirement: A page read refuses an outside page as a missing page

Under a view, `read_memory` SHALL refuse a page outside the view with the same refusal as a missing page. This SHALL hold for a page path, a `unit_ref` and `follow_corrections`. A history read SHALL return only admitted history entries.

#### Scenario: An outside path and a missing path

- **WHEN** a caller reads an outside page under `owner_memory`
- **AND** the same caller reads a path that does not exist
- **THEN** both refusals carry the same code and the same message

### Requirement: Walks, counts and pointers name admitted pages only

Under a view, `browse_memory`, `viewer_map`, `connect_memory` and every listing SHALL walk and count admitted pages only. The reference gate SHALL strip each link, relation target, `superseded_by` value, citation and source pointer that names a page outside the view.

#### Scenario: A memory note links to an outside note

- **WHEN** a memory note links to an outside note and a caller reads the memory note under `owner_memory`
- **THEN** the reply names no path, title or ref of the outside note

#### Scenario: A folder count under a view

- **WHEN** a caller browses a folder that holds memory notes and outside pages under `owner_memory`
- **THEN** the counts include the memory notes only

### Requirement: Caches and continuation tokens carry the view

Every verdict cache and result cache that keys on the caller's ceiling or admission identity SHALL include the view in its key. A continuation token SHALL bind its view. The service SHALL refuse a token under a different view, or under no view, as an invalid token.

#### Scenario: A token minted without the view

- **WHEN** a caller pages a read without a view, then sends the token under `owner_memory`
- **THEN** the service refuses the token as invalid

#### Scenario: A full read does not serve a later view read from cache

- **WHEN** the owner runs a read without a view and then the same read under `owner_memory`
- **THEN** the second reply holds no outside page

### Requirement: Writes under a view stay inside the view scope

A view SHALL only narrow writes. Under a view, a write SHALL pass two checks. The caller could make it without the view. Its resulting page belongs to the view scope. A write that only the view scope check refuses SHALL refuse with `READ_VIEW_WRITE_OUTSIDE`, decided from the proposed page alone. A write that the caller could not make without the view SHALL keep its existing refusal. A write to an existing page outside the view SHALL refuse with the answer for an unavailable target.

#### Scenario: A create inside the view scope

- **WHEN** a caller creates a note in a folder that the view scope selects, under `owner_memory`
- **THEN** the note is created

#### Scenario: A view does not widen a restricted writer

- **WHEN** a non-owner connector, which creates only in a capture folder, creates a note in the view scope under `owner_memory`
- **AND** the note's folder is not a capture folder
- **THEN** the service refuses the create with the connector's existing refusal

#### Scenario: An edit moves a page out of the view

- **WHEN** a caller edits a memory note under `owner_memory` so that the result leaves the view scope
- **THEN** the service refuses with `READ_VIEW_WRITE_OUTSIDE`
- **AND** the note does not change

#### Scenario: An edit of an outside page

- **WHEN** a caller edits an outside page under `owner_memory`
- **THEN** the refusal equals the refusal for a path that does not exist

### Requirement: Each reply confirms its view and discovery lists the served kinds

Each successful reply to a call under a view SHALL carry the view kind in the result `_meta` under `io.exomem/read_view`. The service contract SHALL list the feature `read_views` and a `read_views` list of the kinds that the release serves. A caller that requires a view SHALL treat a reply without the matching echo as unconfirmed and SHALL NOT use it.

#### Scenario: A reply under a view

- **WHEN** a caller searches under `owner_memory`
- **THEN** the result `_meta` carries `io.exomem/read_view` with `owner_memory`

#### Scenario: A release that predates the view

- **WHEN** a caller sends the key to a release whose service contract lacks the `read_views` feature
- **THEN** the caller does not use the reply, because it carries no echo

### Requirement: A narrow view reads only the admitted vector rows

A named bound limits the size of a narrow admitted set. On a `service-v1` cell with a narrow admitted set, the vector lane and the unit lane SHALL read only the admitted rows. They SHALL read them through the primary keys of `chunks` and `semantic_unit_vectors`. The results SHALL equal the results of the full scan for the same admitted set, ties included.

#### Scenario: A narrow search

- **WHEN** a caller searches under `owner_memory` on a `service-v1` cell whose view scope holds fewer pages than the bound
- **THEN** the vector lane reads only the rows of admitted pages
- **AND** the hits equal the hits of a full scan with the same admitted set

### Requirement: A declared view records a state floor

A policy commit that leaves a `serves_view` scope SHALL record the optional state compatibility ID `read-views-v1` before it commits. A commit that leaves no such scope SHALL drop the ID after it commits. A vault that never declared a scope SHALL carry no ID.

#### Scenario: The first serving scope

- **WHEN** the owner commits a policy with the first `serves_view` scope
- **THEN** the state manifest records `read-views-v1`
- **AND** a release that does not know the ID refuses to start the vault

#### Scenario: The last serving scope is removed

- **WHEN** the owner commits a policy with no `serves_view` scope left
- **THEN** the state manifest no longer records `read-views-v1`

### Requirement: A view read equals the read of the vault without its outside pages

Every registered read-only command SHALL answer under a view as the same command answers on the same vault with every outside page and row removed. A run driven by the command registry, on a running server, through the MCP door, SHALL prove it. A new read-only command SHALL join the run without a change to the test.

#### Scenario: The differential run

- **WHEN** the run builds a FULL vault with owner-memory notes, compiled notes, captured Sources with passages and structured collection rows
- **AND** relations, supersession and links in FULL cross the view boundary
- **AND** each outside page carries a unique canary in its title, body, tags and slug
- **AND** the run builds TWIN, which is FULL minus every outside page and collection row
- **AND** the run calls each registered read-only command on FULL under `owner_memory`, through the MCP door
- **AND** the arguments are hostile: outside canaries as queries, outside paths, unit refs, `relation_of` values, anchors and tags of outside pages
- **AND** one argument set sends a continuation token minted without the view
- **THEN** no outside canary, path, ref or hash appears in any serialized reply
- **AND** each reply equals the same call's reply on TWIN under `owner_memory`, without call ids and timestamps
- **AND** the only differences are the effects and exceptions that the kernel names for a filtering caller
- **AND** the two replies hold the same items, order, scores, counts and pointers
- **AND** each reply echoes `owner_memory`
- **AND** the refusal for an outside path equals the refusal for a missing path

#### Scenario: A new read joins the run

- **WHEN** the command registry gains a read-only command that has no sample in the run
- **THEN** the run fails before any comparison
