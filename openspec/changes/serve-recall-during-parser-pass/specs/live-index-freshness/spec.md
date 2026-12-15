## ADDED Requirements

### Requirement: Answer reads serve during a parser pass

A parser pass SHALL be treated as an eventually consistent state, not as an unavailable index. While the stored parser version differs from the running one, answer reads SHALL serve the rows of their snapshot and SHALL NOT refuse for that reason alone. Answer reads are search, recall and activation, and page and graph reads for display. Each such answer SHALL carry the registry notice, the pass's progress and a `parser_pass` degraded marker.

#### Scenario: Search answers during a parser pass

- **WHEN** the pass has re-derived some pages and a caller searches with a query
- **THEN** the search returns hits from the snapshot's rows
- **AND** the answer carries the registry notice, the pass's progress and the `parser_pass` degraded marker

### Requirement: A stale parent returns only as a page hit

During a parser pass, a parent whose stored summary predates the running parser SHALL be returned only as a page hit. Its units SHALL be left out. A unit identity from an earlier parser SHALL NOT be returned.

#### Scenario: A stale parent returns as a page hit

- **WHEN** a matching page's stored summary predates the running parser
- **THEN** the page can be returned as a page hit
- **AND** none of its stored units is returned

### Requirement: Nothing reads as exact during a parser pass

While a parser pass runs, an answer that a later page could change SHALL NOT read as exact. A unit filter, a unit lookup that finds nothing, a unit-edge total and a semantic count SHALL each report partial or unknown, never an exact empty answer or zero.

#### Scenario: A filtered request never reads as exact during a pass

- **WHEN** a request filters units by kind during a pass and finds no unit
- **THEN** the answer is marked partial and says that stored pages are still being re-read
- **AND** a semantic count requested during the pass reads unknown

### Requirement: Decision reads refuse during a parser pass

A check whose result decides a write SHALL keep refusing until the parser pass finishes. This covers whether an edit drops a referenced unit, a unit move or correction, and a usage count that can remove a category.

#### Scenario: A decision read still refuses

- **WHEN** an edit during a pass would drop a unit that a stored reference names
- **THEN** the edit is refused as before the pass

### Requirement: Access stays current during a parser pass

During a parser pass, release decisions SHALL keep reading admission facts only at the current facts version. A caller whose access is restricted SHALL receive the registry notice without the pass's figures.

#### Scenario: A restricted caller sees no figures

- **WHEN** a caller whose access is restricted searches during a pass
- **THEN** the answer carries the notice without the pass's figures
- **AND** no page that the current admission facts withhold from that caller is returned

### Requirement: A registry pass batch costs work in proportion to its own pages

The registry pass SHALL reuse the resident link resolver from one batch to the next. A batch SHALL NOT reread every stored page's path and title. A commit that changes the vault triple between two batches SHALL make the next batch rebuild the resolver, so no batch derives links from a stale resolver.

#### Scenario: A multi-batch pass builds the resolver once

- **WHEN** a registry pass runs over several batches with no commit between them
- **THEN** the link resolver is built at most once for the pass

#### Scenario: A commit between batches is not missed

- **WHEN** a page commit lands between two batches of a pass
- **THEN** the next batch derives links that resolve to the committed page
