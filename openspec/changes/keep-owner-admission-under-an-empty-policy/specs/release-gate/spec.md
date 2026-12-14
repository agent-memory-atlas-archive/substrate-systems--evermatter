## ADDED Requirements

### Requirement: An owner under an empty policy reuses proven page-local verdicts

For an owner under an empty policy, a release verdict that depends on a page's own bytes alone SHALL be publishable and reusable across requests. The identity that a verdict is held under SHALL name the policy fingerprint, the grants hash, the audience, the purpose, the connector boundary, the tombstones and the collection layer placement. It SHALL NOT name the store revision. A change of any named input SHALL retire every verdict held under the older identity.

#### Scenario: A warm repeat decides no ordinary page live

- **WHEN** an owner under an empty policy repeats a request over ordinary pages that no change has touched
- **THEN** no ordinary page is decided live
- **AND** the admitted set and the unit verdicts equal those of the same request with every cache cleared

#### Scenario: An edit is read by the next request

- **WHEN** the owner edits an ordinary page and makes the next request
- **THEN** the request decides that page from its new bytes
- **AND** no verdict of the older bytes is reused

#### Scenario: A change of the identity retires kept verdicts

- **WHEN** a tombstone is added, a collection layer is added or moved, the connector ceiling or read view changes, the purpose changes, or the first policy file is added
- **THEN** every verdict held under the older identity is decided again
- **AND** the request that follows is decided as in a cold process

### Requirement: A page that needs a live decision keeps it under an empty policy

A collection-layer page, a RAW-marked page, a payload-tree page and any page read under a bound writer SHALL be decided live on every request. A request under an authorization session, a blocked policy or an unresolved caller SHALL publish and reuse no verdict. The release level of every page, the collection store's verdicts and the final guard SHALL be the same as without reuse.

#### Scenario: A page that becomes collection-owned is decided live

- **WHEN** an ordinary page is moved into a collection layer with no change to its bytes
- **THEN** the next request decides it through the collection store
- **AND** no verdict kept for its earlier path is used

#### Scenario: A RAW-marked, payload-tree or collection page is never kept

- **WHEN** the owner requests a RAW-marked page, a payload-tree page or a collection-layer page, including a collection page whose render is stale
- **THEN** the page is decided live on every request

#### Scenario: A bound writer and a session keep their live decision

- **WHEN** a request runs under a bound collection writer, an authorization session, a blocked policy or an unresolved caller
- **THEN** it publishes no verdict and reuses none
- **AND** it decides every page as before this requirement

### Requirement: A context projection under an empty policy keeps only derived parts

The projection of a full-access source MAY keep its current-state units, methods, skill block and switched-off flag across requests, never the page text. The key SHALL name the page's content hash, the identity of the verdict requirement, the caller's purpose and restricted bit, the roles, the status registry, the selected definitions and the current date. The source's admission SHALL be decided live before any lookup.

#### Scenario: Each input of a kept projection retires it

- **WHEN** the page's content, the purpose, the caller's restricted bit, the roles, the status registry, the selected definitions or the current date changes
- **THEN** the next request builds the projection again and does not reuse the older one

#### Scenario: A kept projection never skips a refusal

- **WHEN** the source's admission refuses a caller whose projection was kept for an earlier request
- **THEN** the request returns the refusal and the kept projection is not used

### Requirement: A projection is kept only when every part of it is page-local

A projection SHALL be kept only when its page is page-local, no unit has a supersedes relation, every method unit is page-local and its methods exist.

#### Scenario: A projection with a supersedes relation is not kept

- **WHEN** a source's projection holds a unit that has a supersedes relation, or a method unit that names another page or a prose name
- **THEN** the projection is built again on the next request
