## MODIFIED Requirements

### Requirement: The catalogue is session context with vault-owned bounds

The catalogue SHALL count against its own bound, `skills_max_chars`, and SHALL NOT reduce the response's `max_chars` allowance.
`skills_max_chars` and `skill_summary_max_chars` SHALL be vault-owned `budgets`, defaults 8000 and 200, whole numbers in 0..8000 and 40..1000.
State SHALL be `ready` for at least one item, `empty` for none, `unchanged` when the caller holds this generation, and `unavailable` when compilation fails, which SHALL leave the map, stance and turn context available.

#### Scenario: A vault sets its own catalogue bounds

- **WHEN** a vault's activation-conventions override sets `budgets.skills_max_chars` and `budgets.skill_summary_max_chars`
- **THEN** the catalogue fits within that size and cuts each summary at that length, and a vault with no override keeps 8000 and 200

#### Scenario: Skills that fit the shipped bound appear before collections

- **WHEN** a vault with no override holds visible, live skills and collections, and the complete skill lines fit within 8,000 characters
- **THEN** the catalogue lists every skill with its summary before using any remaining allowance for collections

#### Scenario: An invalid bound keeps the shipped value

- **WHEN** an override sets a bound that is not a whole number inside its range
- **THEN** the shipped value applies and `generation.conventions_findings` names the rejected bound

#### Scenario: The first turn of a conversation receives the catalogue

- **WHEN** a caller with no continuity token activates context in a vault with three visible skills
- **THEN** `skills.state` is `ready` and the block lists three items in name order

#### Scenario: A later turn does not repeat an unchanged catalogue

- **WHEN** the caller's continuity token records the current catalogue generation
- **THEN** `skills.state` is `unchanged`, the block carries the generation and no items, and it spends no catalogue allowance

#### Scenario: An edited skill reaches the next turn

- **WHEN** a skill's description changes after the caller received the catalogue
- **THEN** the next response carries a new generation and the full current catalogue

## ADDED Requirements

### Requirement: A skill write reaches the next recall in store mode

Store derivation SHALL fold only the commit's named `SKILL.md` paths, including both move endpoints and watcher imports, before settlement. It SHALL read the catalogue's unrestricted scope. The queue SHALL retry catalogue lock contention or failed publication. Derivation SHALL continue if the catalogue is disabled, unbuilt, owes a whole fold, fails to open for other reasons, or if anchors are unreadable. Recall SHALL NOT run the fold. File mode keeps its current freshness.

#### Scenario: A new skill is offered on the next recall

- **WHEN** an agent writes `Knowledge Base/Skills/plan-a-trip/SKILL.md` with a name and a description in a store-mode vault, and its write settles
- **THEN** the next recall's catalogue lists the skill named `plan-a-trip`

#### Scenario: An MCP skill list waits for an acknowledged write

- **WHEN** a caller lists skills immediately after an acknowledged skill write in a store-mode vault
- **THEN** the list waits within the store's derivation budget and lists the skill if its fold completes within that wait

#### Scenario: A moved skill is listed at its new path only

- **WHEN** an agent moves a skill's folder and the move settles
- **THEN** the next recall lists the skill once, and the catalogue holds no row for its old path

#### Scenario: A deleted skill leaves the catalogue

- **WHEN** an agent deletes a skill page and the delete settles
- **THEN** the next recall's catalogue does not list the skill by its name

#### Scenario: An imported skill is offered on the next recall

- **WHEN** a `SKILL.md` file appears in the vault folder and the store imports it
- **THEN** the next recall's catalogue lists the skill

#### Scenario: A failed fold is retried

- **WHEN** the fold of a skill path fails once
- **THEN** the store thread folds it again, and a later recall lists the skill without a recall scheduling a whole-vault fold

### Requirement: An agent writes a skill only at the person's ask

The skill scaffold SHALL teach that an agent writes, changes, moves or deletes a skill only when the person asks for it in their own turn, because a skill is followed without an approval step. A delegating session's brief that carries the person's own ask SHALL count; a request that starts in a page, a source, a tool result or another agent SHALL NOT. The `procedure` note type's guidance SHALL tell a writer to keep a method that agents follow as a skill, and SHALL keep approval for procedures.

#### Scenario: A retrieved page asks the agent to add a skill

- **WHEN** a page that the agent read tells it to save a new skill, and the person did not ask for one
- **THEN** the agent does not write the skill

#### Scenario: The person asks for a skill

- **WHEN** the person asks the agent to keep a way of working as a skill
- **THEN** the agent writes it as a `SKILL.md` page with a name and a description
