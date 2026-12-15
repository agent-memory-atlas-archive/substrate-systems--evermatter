## Context

`rederive.read()` reports the registry state `unknown` whenever the stored parser version differs from `semantic_index.PARSER_VERSION`. About twenty call sites refuse on that flag. The first on the search path refuses before the cache and before any lane. Rows already carry their own parser version: `semantic_units.parser_version` and `parser_version` in each page's stored summary. `semantic_index.Interpretations.parent` already rejects a stale summary, one parent at a time.

## Decisions

### Two classes of reader

Every site that checks the parser falls into one of two classes. A comment at each site names its class.

- **Answer reads** return results to a caller: page search, BM25 and FTS, the title-contact and carry lanes, unit search lanes, semantic parent-path seeding, graph reads for display, unit-edge totals, unit embeds and the recall lanes. During a pass they serve the snapshot's rows.
- **Decision reads** decide a write: the unit reference check that stops an edit from dropping a referenced unit, unit moves and corrections, and vocabulary usage counts that can remove a category. During a pass they refuse as before.

Search, recall, activation and display reads mark the request as an answer read. Every other caller keeps the refusal. The exception requires a known earlier parser and a compatible owner schema. It gives no authority to interpret a newer or unrecognised format.

### Stale parents become page hits

`AdmittedParents` skips complete summaries that predate the running parser. `require_complete` still raises for other incompleteness. The parent stays a page hit where the lane returns pages. Only current units can qualify the page for a unit filter. Interpreting candidates precedes the result limit, so parsing them again at query time would have no bound.

### Nothing reads as exact

While the pass runs, an answer that a later page could change says so. Unit filters, unit lookups that find nothing, unit-edge totals and semantic counts report partial or unknown. Every answer carries the existing registry notice and a `parser_pass` degraded marker. A restricted caller gets the notice without the figures.

### Access is unchanged

Release reads admission facts only at the current facts version, so a page whose stored facts are stale falls back to its own release check or is withheld. The parser gate never decided release.

### Readiness

`retrieval.parser_pass` reports `state` (`running`, `current` or `unknown`), `pages_done`, `pages_total`, `required_parser` and `recorded_parser`. It adds no retrieval state and no reason, because a reason makes the process not ready, and the upgrade wait, the supervisor and cell monitoring each read a closed state set.

The worker counts the distinct paths in the walk on the first batch and after an intervening commit. Each subsequent batch adds its page count. The cursor holds both counts and the store revision in the same transaction. Readers use the counts only for that revision. This keeps catalogue scans off the request path and avoids reporting stale counts after a concurrent write.

### Resolver reuse

`rederive_pages` gives each batch its transaction's vault triple, so the derivation reuses the resident resolver and hands back its catalogue delta after the commit. A write that bypasses the commit changes the triple, so the next batch rebuilds instead of reusing a stale resolver.

## Risks

- Revision-keyed caches turn over at each batch of a pass. The change journal keeps that incremental. The outcome test records serving latency during a pass.
- A facts-only bump still restarts the full pass. Decoupling the admission-facts version from the parser version is a separate change.
