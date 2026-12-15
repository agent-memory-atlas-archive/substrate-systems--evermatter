## ADDED Requirements

### Requirement: Readiness reports a running parser pass

During a parser upgrade, readiness SHALL report the pass state in `retrieval.parser_pass`. Direct loopback probes SHALL include progress and both parser versions. Remote probes SHALL receive the state alone. A running pass SHALL NOT change `status`, `retrieval.state`, `admitted`, `reasons` or takeover eligibility.

#### Scenario: A running parser pass is reported without changing readiness

- **WHEN** a local installer probes a ready process during a parser upgrade
- **THEN** readiness reports `retrieval.parser_pass.state` as `running` with the pages done, the pages in total and both parser versions
- **AND** `status`, `retrieval.state`, `admitted` and `reasons` are the same as without the pass

#### Scenario: A remote probe reaches the worker over loopback

- **WHEN** the service manager forwards a remote readiness probe to its worker
- **THEN** the parser block reports only the state
- **AND** a later direct local probe can still read the figures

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
