## ADDED Requirements

### Requirement: An ordinary page admission writes no receipt under an empty policy

Under an empty policy (fingerprint `missing`, no rules, never blocked), admitting a page-local ordinary path to a candidate set SHALL NOT append a receipt row, and the request SHALL NOT read the page bytes for one. A page-local ordinary path is not in a collection layer, not RAW-marked, not in a payload tree and not read under a bound writer. The rule SHALL hold on every request, warm or cold. Every other path SHALL record as before, and the final guard's receipts SHALL NOT change.

#### Scenario: A cold and a warm request write no admission-only row

- **WHEN** an owner under an empty policy runs a request that admits ordinary candidate pages, once with every cache cleared and once again warm
- **THEN** neither request appends an admission-only outcome row for an ordinary page
- **AND** neither request reads an ordinary page to hash it for a receipt

#### Scenario: The admitted set and the verdicts do not change

- **WHEN** the same request runs with the rule and without it
- **THEN** the admitted set and the verdict of every served unit are equal

#### Scenario: A page that needs a live decision still records

- **WHEN** an owner under an empty policy admits a collection-layer page, a RAW-marked page or a payload-tree page
- **THEN** its outcome is recorded with its refs, hashes, sizes and level as before

#### Scenario: The first policy file restores the rows

- **WHEN** a policy file is added to a vault that had an empty policy
- **THEN** the next request records an outcome row for each admitted ordinary path again

#### Scenario: The final guard still receipts what it serves

- **WHEN** the same request reaches the final guard with served units
- **THEN** the guard's receipts equal those of the same request without the rule
