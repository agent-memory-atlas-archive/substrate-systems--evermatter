## Why

A release that raises `semantic_index.PARSER_VERSION` makes the store derive every stored page again. Until that pass reaches the last page, every search refuses with `RETRIEVAL_INDEX_WARMING` and recall abstains as unavailable. The refusal assumed the pass is short. On a large vault it runs for hours, so recall is down for hours after an otherwise successful install (incident observed 2026-12-15). Readiness reports nothing during that time, so the installer and the supervisor report success.

A parser pass is an eventually consistent state: the pass walks pages in path order and never drops one. The store already serves rows with a notice during a schema or access-policy pass. Only the parser pass refuses.

Two further causes make the outage long. Each 32-page batch of the pass rereads every page's path and title and rebuilds the link resolver, so the cost of the whole pass grows with the square of the page count. And the parser version also restarts the pass for changes that alter no semantic unit, such as a new admission-facts version.

## What Changes

- Search, recall and other answer reads serve the snapshot's rows during a parser pass. A parent whose stored summary predates the running parser returns as a page hit, and its units are left out, so a stale unit identity never surfaces. The answer carries the existing registry notice, the pass's progress and a `parser_pass` degraded marker.
- While the pass runs, nothing reads as exact. A unit filter, a unit lookup, a unit-edge total and a semantic count report partial or unknown, never an exact empty answer or zero.
- Decision reads keep their refusal. Unit reference checks on edits, unit moves and corrections, and vocabulary usage counts that can remove a category still refuse until the pass finishes.
- `/health/ready` reports the pass in `retrieval.parser_pass` with its progress. It adds no retrieval state and no reason, so `status`, takeover and every reader of the closed state set keep their meaning. The unattended upgrade prints the pass and finishes.
- The registry pass reuses the resident link resolver across its batches, so the cost of one batch no longer grows with the vault.
- This change amends the scenario "A parser upgrade never becomes an exact empty answer" of the active change `make-epistemic-language-dynamic` to the partial-not-exact contract.

## Capabilities

### Modified Capabilities

- `live-index-freshness`: recall stays available while a parser pass runs; the registry pass reuses its link resolver across batches.
- `install-readiness`: readiness reports a running parser pass without changing readiness status (new requirement).

## Impact

- Code: `find.py`, `lexstore.py`, `semantic_index.py`, `epistemic_graph.py`, `unit_edges.py`, `unit_embeds.py`, `vocabulary/usage.py`, `vault_store/read.py`, `vault_store/rederive.py`, `vault_store/derive.py`, `vault_store/resident_catalogue.py`, `runtime_readiness.py`, `scripts/_unattended-upgrade.sh`.
- Behaviour: after a parser bump, recall answers at once with a notice instead of refusing until the pass ends. Write-side checks are unchanged.
- Existing debt, not changed here: a pass for a newer owner schema still refuses through the same unknown registry state.
