## Why

A release that raises `semantic_index.PARSER_VERSION` makes the store derive every stored page again. Until that pass reaches the last page, search refuses with `RETRIEVAL_INDEX_WARMING` and recall reports that memory is unavailable. Readiness gives the installer and supervisor no indication of the outage. The incident on 2026-12-15 exposed this gap.

A parser pass walks pages in path order and preserves the page content. Readers can use that content while the pass updates the derived rows.

Two further causes make the outage long. Each 32-page batch of the pass rereads every page's path and title and rebuilds the link resolver, so the cost of the whole pass grows with the square of the page count. And the parser version also restarts the pass for changes that alter no semantic unit, such as a new admission-facts version.

## What Changes

- Search, recall and other answer reads serve the snapshot's rows during a parser pass. A parent whose stored summary predates the running parser returns as a page hit, and its units are left out, so a stale unit identity never surfaces. The answer carries the existing registry notice, the pass's progress and a `parser_pass` degraded marker.
- While the pass runs, nothing reads as exact. A unit filter, a unit lookup, a unit-edge total and a semantic count report partial or unknown, never an exact empty answer or zero.
- Decision reads keep their refusal. Unit reference checks on edits, unit moves and corrections, and vocabulary usage counts that can remove a category still refuse until the pass finishes.
- `/health/ready` reports the pass in `retrieval.parser_pass` with its progress. It adds no retrieval state and no reason, so `status`, takeover and every reader of the closed state set keep their meaning. The unattended upgrade prints the pass and finishes.
- The registry pass reuses the resident link resolver across batches. Search and readiness read progress from the cursor that the worker commits.
- This change amends the scenario "A parser upgrade never becomes an exact empty answer" of the active change `make-epistemic-language-dynamic` to the partial-not-exact contract.

## Capabilities

### Modified Capabilities

- `live-index-freshness`: recall stays available while a parser pass runs; the registry pass reuses its link resolver across batches.
- `install-readiness`: readiness reports a running parser pass without changing readiness status (new requirement).

## Impact

- Code: `find.py`, `lexstore.py`, `semantic_index.py`, `epistemic_graph.py`, `unit_edges.py`, `unit_embeds.py`, `vocabulary/usage.py`, `vault_store/read.py`, `vault_store/rederive.py`, `vault_store/derive.py`, `vault_store/resident_catalogue.py`, `runtime_readiness.py`, `scripts/_unattended-upgrade.sh`.
- Behaviour: after a parser bump, recall answers at once with a notice instead of refusing until the pass ends. Write-side checks are unchanged.
- Existing debt, not changed here: a pass for a newer owner schema still refuses through the same unknown registry state.
