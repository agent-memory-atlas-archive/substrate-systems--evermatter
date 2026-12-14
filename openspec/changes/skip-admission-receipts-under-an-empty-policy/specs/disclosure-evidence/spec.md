## ADDED Requirements

### Requirement: A full release of a receipt-ordinary path writes no receipt row under an empty policy

Under an empty policy, a decided receipt-ordinary path that the request releases in full SHALL NOT append a receipt row, and the request SHALL NOT read its bytes for one. A receipt-ordinary path is not RAW-marked, not in a payload tree, not in a collection layer and not read under a bound writer. The rule SHALL hold for every recording caller, on every request, with or without a collection store. Every other path, every withheld outcome and an unavailable decision SHALL record as before.

#### Scenario: A cold and a warm request write no row for an ordinary path

- **WHEN** an owner under an empty policy runs a request that releases ordinary Markdown pages and ordinary binaries in full, once with every cache cleared and once again warm
- **THEN** neither request appends an outcome row for an ordinary path, including a page that the request serves
- **AND** neither request reads an ordinary path to hash it for a receipt

#### Scenario: The admitted set and the verdicts do not change

- **WHEN** the same request runs with the rule and without it
- **THEN** the admitted set and the verdict of every served unit are equal

#### Scenario: A path that needs a live decision still records

- **WHEN** an owner under an empty policy decides a collection-layer page, a RAW-marked page or a payload-tree page
- **THEN** its outcome is recorded with its refs, hashes, sizes and level as before

#### Scenario: A bound writer still records

- **WHEN** a request under a bound writer decides an ordinary path under an empty policy
- **THEN** its outcome is recorded as before

#### Scenario: A withheld row still records

- **WHEN** an owner under an empty policy decides an ordinary path that a content floor withholds, such as one above a connector ceiling
- **THEN** a withheld outcome row is recorded for it

#### Scenario: An unavailable read stays visible

- **WHEN** a decision for an ordinary path is unavailable under an empty policy, as for a tombstoned path
- **THEN** a withheld outcome row is recorded for it

#### Scenario: The first policy file restores the rows

- **WHEN** a policy file is added to a vault that had an empty policy
- **THEN** the next request records an outcome row for each decided ordinary path again
