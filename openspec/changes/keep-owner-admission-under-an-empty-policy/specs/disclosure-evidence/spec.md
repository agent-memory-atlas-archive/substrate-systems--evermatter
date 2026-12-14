## ADDED Requirements

### Requirement: An owner under an empty policy writes no admission-only receipt for an ordinary page

A request by an owner under an empty policy SHALL NOT append a receipt outcome for an ordinary page whose only decision is admission to a candidate set. The request SHALL NOT read or hash such a page to build a receipt. This follows the rule that ungoverned L6 recall produces no receipt. A page that the final guard serves, a collection page, a RAW-marked page, a credential block and every governed decision SHALL keep their receipts under the existing requirements.

#### Scenario: A steady-state activation writes no admission-only row

- **WHEN** an owner under an empty policy repeats a read that decides many ordinary candidate pages
- **THEN** no "released" outcome row is appended for a page that was only admitted
- **AND** no ordinary page is read to be hashed for a receipt

#### Scenario: The final guard still receipts what it serves

- **WHEN** the same request reaches the final guard with served units
- **THEN** its receipts equal those of the same request with every cache cleared

#### Scenario: A governed decision keeps its receipt

- **WHEN** the owner reads a collection page, a RAW-marked page, or a page decided under a non-empty policy
- **THEN** the decision is receipted with its refs, hashes, sizes and level as before
