## ADDED Requirements

### Requirement: A capture note claims the path its Markdown original left

A move of a captured Markdown original SHALL keep the original's bytes, so the original SHALL record no lineage of its own. The note's lineage entry for that move SHALL also name, as `original_path`, the path the original left. That path SHALL be one of the note's prior paths under "Links resolve through a page's prior paths", so a link that still names it SHALL resolve to the note. An undo SHALL remove the entry and its claim.

#### Scenario: A kept link to a moved Markdown original resolves to its capture

- **WHEN** a move of a captured Markdown original keeps the links that name the original's old path
- **THEN** the original keeps its bytes and the note's new lineage entry names the original's old path as `original_path`
- **AND** a link to that old path resolves to the note at its new path
- **AND** an undo of the move removes the entry and its claim
