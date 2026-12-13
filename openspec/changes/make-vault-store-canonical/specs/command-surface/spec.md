## ADDED Requirements

### Requirement: A capture note claims the path its Markdown original left

A move of a captured Markdown original SHALL keep the original's bytes. The note's lineage entry for that move SHALL name the path the original left as `original_path`, and the note SHALL claim that path as a prior path. The original's current path SHALL claim nothing. A metered move of the original SHALL charge the pages that link to a claimed path to the upload floor.

#### Scenario: A kept link to a moved Markdown original resolves to its capture

- **WHEN** a move of a captured Markdown original keeps the links that name the original's old path
- **THEN** the original keeps its bytes and the note's new lineage entry names the original's old path as `original_path`
- **AND** a link to that old path resolves to the note at its new path
- **AND** a later move of the original reserves upload-floor room for the pages that link to that old path
- **AND** a move of the original back to that old path makes the link resolve to the original again
- **AND** an undo of the move removes the entry and its claim
