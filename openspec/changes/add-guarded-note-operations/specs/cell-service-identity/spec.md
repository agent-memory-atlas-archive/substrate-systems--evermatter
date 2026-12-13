## ADDED Requirements

### Requirement: The cell package carries the upgrade barrier file

The cell package SHALL carry a byte copy of `infra/contracts/upgrade-barriers-v1.json`. A test SHALL keep the copy equal to the source file. Discovery SHALL read the copy once, at composition, and SHALL NOT read it per request.

#### Scenario: The package copy drifts from the source

- **WHEN** a change edits the barrier file and not its package copy
- **THEN** the barrier test fails

### Requirement: Discovery reports the newest upgrade barrier

Discovery SHALL report `upgrade_barrier` from the package copy. The field SHALL name the highest barrier version at or below the running release's version. It SHALL list every entry at that version, with its id, scope and kind. When no entry lies at or below the running release, the state SHALL be `observed` with a null version.

#### Scenario: The release is past one barrier

- **WHEN** the barrier file lists entries at a version below the running release and at a version above it
- **THEN** discovery reports the lower version and its entries
- **AND** it does not report the entry above the running release

#### Scenario: Two entries share the newest version

- **WHEN** two entries list the same version, and that version is the newest at or below the running release
- **THEN** discovery reports both entries under that version

#### Scenario: No barrier lies at or below the release

- **WHEN** every entry's version is above the running release
- **THEN** discovery reports the state `observed` with a null version and no entries

### Requirement: An unreadable barrier report is unknown

Discovery SHALL report the state `unknown` with a null version when the package copy is missing or invalid. It SHALL do so when the running version does not parse as `MAJOR.MINOR.PATCH`. Discovery SHALL NOT report an unknown barrier as no barrier.

#### Scenario: The running version does not parse

- **WHEN** the running version is a development version that is not `MAJOR.MINOR.PATCH`
- **THEN** discovery reports the state `unknown` with a null version

#### Scenario: The package copy is missing

- **WHEN** the package holds no barrier copy
- **THEN** discovery reports the state `unknown`
- **AND** the rest of discovery answers
