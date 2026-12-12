## ADDED Requirements

### Requirement: The learning instruction asks for a fitting skill on every turn
The learning instruction SHALL say that the user's Evermatter keeps skills, the user's written procedures for repeated tasks. It SHALL ask the agent, on every turn, to read and follow a listed skill whose description fits the request before writing anything the user will see. It SHALL ask the agent to tell the user when it cannot read that skill.

#### Scenario: A listed skill is followed on a later turn
- **WHEN** a recall listed a skill that writes messages in the user's name, and on a later turn the user asks for a text to a friend
- **THEN** the agent reads that skill before it drafts the text and the draft follows the skill

#### Scenario: A skill that cannot be read is reported
- **WHEN** the agent tries to read a listed skill that fits the request and the read fails
- **THEN** the agent tells the user before it writes the requested text
