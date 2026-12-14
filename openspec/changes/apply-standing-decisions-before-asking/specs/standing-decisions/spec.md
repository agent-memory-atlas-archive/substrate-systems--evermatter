## ADDED Requirements

### Requirement: Categories mark standing units by a registry trait
The registry SHALL define the category trait `standing`, and the shipped pack SHALL give it to the `decision` and `constraint` categories. A vault overlay entry that carries only `traits` SHALL add it to another category. Code SHALL select standing units by the trait alone, never by a category key.

#### Scenario: A core decision unit is standing
- **WHEN** a page holds a unit whose category is `decision`
- **THEN** the unit counts as standing

#### Scenario: A vault adds the trait to its own category
- **WHEN** a vault overlay gives `standing` to a category the vault defines
- **THEN** units of that category count as standing in that vault, and in no other

### Requirement: Recall serves the standing decisions on the turn's reach
For a turn with task context, recall SHALL serve a `decisions` block of the standing units on the pages that the task context reaches, admitted as the recorded positions block admits units, within `budgets.decisions_max_chars`. The block SHALL compile on every turn.

#### Scenario: The framing asks the agent to apply
- **WHEN** recall serves a `decisions` block
- **THEN** its framing asks the agent to apply a decision that settles the turn and to ask only about what it leaves open
- **AND** the block is never held for the conversation

#### Scenario: A reached page holds a decision
- **WHEN** the turn's task context reaches a page with an admitted standing unit
- **THEN** the `decisions` block lists that unit with its text, date, page title and ref

#### Scenario: A superseded decision is not current
- **WHEN** a standing unit has a valid successor
- **THEN** the block does not list it as a current item

#### Scenario: Nothing reached holds a decision
- **WHEN** no reached page holds an admitted standing unit
- **THEN** recall serves no `decisions` block

### Requirement: A served decision shows what it replaced
Each item in the `decisions` block SHALL carry the unit that it replaced through a typed replacement edge, with that unit's text and date, when one exists. The trail SHALL be one step, and the item SHALL name its ref so the agent can read a longer history.

#### Scenario: A changed decision shows its trail
- **WHEN** a standing unit supersedes an earlier unit
- **THEN** its item carries the earlier unit's text and date as what it replaced
