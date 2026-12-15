## ADDED Requirements

### Requirement: Readiness reports a running parser pass

While the store's registry pass re-derives stored pages for a newer parser version, readiness SHALL report the pass in `retrieval.parser_pass` with its state, its progress and both parser versions. A running pass SHALL NOT change `status`, `retrieval.state`, `admitted`, `reasons` or takeover eligibility, because recall serves during the pass.

#### Scenario: A running parser pass is reported without changing readiness

- **WHEN** a ready process serves while its store re-derives pages for a newer parser version
- **THEN** readiness reports `retrieval.parser_pass.state` as `running` with the pages done, the pages in total and both parser versions
- **AND** `status`, `retrieval.state`, `admitted` and `reasons` are the same as without the pass

#### Scenario: The cursor does not cover this revision

- **WHEN** a parser pass starts or a commit changes the store between batches
- **THEN** the pass reports unknown page counts until a batch records progress for the new revision
- **AND** the next batch includes any change to the set of paths in its counts

### Requirement: An unattended upgrade does not wait for a parser pass

An unattended upgrade SHALL report a running parser pass with its progress and SHALL finish without waiting for the pass.

#### Scenario: An upgrade finishes during a parser pass

- **WHEN** the upgraded process is ready and its parser pass is running
- **THEN** the upgrade prints the pass's progress
- **AND** the upgrade finishes
