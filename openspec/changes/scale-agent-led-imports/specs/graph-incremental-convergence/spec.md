## ADDED Requirements

### Requirement: A whole-vault publication retires the queued notes it derived

Every whole-vault publication, also one that publishes behind, SHALL retire each
per-path receipt that it observed before its epoch sample and whose page has rows
in the published graph. It SHALL compare the receipt's revision, so a page queued
again after that observation stays queued. A page without rows SHALL stay queued
for per-path repair. No other rule SHALL retire receipts for a whole-vault pass.

#### Scenario: A rebuild after a large import leaves no note to derive again

- **WHEN** more notes are queued than one drain batch holds, a whole-vault pass
  derives them, and one note is written while the pass runs
- **THEN** the publication retires every other queued note that it derived
- **AND** the drain repairs only the note that moved and each page without rows
