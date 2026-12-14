## ADDED Requirements

### Requirement: An unrestricted full release of an ordinary path writes no receipt row under an empty policy

In a vault whose collection store routes at least one path, under an empty policy, a receipt-ordinary path that a request releases in full to an unrestricted caller SHALL NOT append a receipt row or have its bytes read for one. A receipt-ordinary path is not RAW-marked, not in a payload tree, not in a collection layer and not read under a bound writer. Every other row SHALL record as before.

#### Scenario: A cold and a warm request write no row for an ordinary path

- **WHEN** an unrestricted caller in a vault whose collection store routes at least one path, under an empty policy, runs a request that releases ordinary Markdown pages and ordinary binaries in full, once with every cache cleared and once again warm
- **THEN** neither request appends an outcome row for an ordinary path, including a page that the request serves
- **AND** neither request reads an ordinary path to hash it for a receipt

#### Scenario: The admitted set and the verdicts do not change

- **WHEN** the same request runs with the rule and without it, with every cache cleared between the two runs
- **THEN** the admitted set and the verdict of every served unit are equal

#### Scenario: A path that needs a live decision still records

- **WHEN** an unrestricted caller in a vault whose collection store routes at least one path, under an empty policy, decides a collection-layer page, a RAW-marked page or a payload-tree page
- **THEN** its outcome is recorded with its refs, hashes, sizes and level as before

#### Scenario: A bound writer still records

- **WHEN** a request under a bound writer, in a vault whose collection store routes at least one path, decides an ordinary path under an empty policy
- **THEN** its outcome is recorded as before

#### Scenario: A restricted caller keeps every row

- **WHEN** a caller under a connector ceiling, in a vault whose collection store routes at least one path, receives an ordinary path in full under an empty policy
- **THEN** its full-release outcome row is recorded as before

#### Scenario: A withheld row still records

- **WHEN** a caller, in a vault whose collection store routes at least one path, under an empty policy, is refused an ordinary path by a content floor, such as a connector ceiling
- **THEN** a withheld outcome row is recorded for it

#### Scenario: An unavailable read stays visible

- **WHEN** a decision for an ordinary path is unavailable under an empty policy, as for a tombstoned path, in a vault whose collection store routes at least one path
- **THEN** a withheld outcome row is recorded for it

#### Scenario: A request that recorded nothing appends no receipt

- **WHEN** an unrestricted caller's request, in a vault whose collection store routes at least one path, releases only ordinary paths in full under an empty policy, and the receipt store fails
- **THEN** the request is not refused for the receipt failure

#### Scenario: The first policy file restores the rows

- **WHEN** a policy file is added to a vault whose collection store routes at least one path and that had an empty policy
- **THEN** the next request records an outcome row for each decided ordinary path again

#### Scenario: A vault whose store routes no path keeps its existing skip

- **WHEN** a decided path is released under an empty policy in a vault whose collection store routes no path
- **THEN** the existing whole-vault skip applies unchanged: it already drops the row, withheld rows included, and this requirement adds nothing

#### Scenario: A caller is unrestricted when nothing can be withheld from it

- **WHEN** `caller_restricted` reports that nothing, RAW included, can be withheld from the caller
- **THEN** the caller is unrestricted, and any other caller is restricted
