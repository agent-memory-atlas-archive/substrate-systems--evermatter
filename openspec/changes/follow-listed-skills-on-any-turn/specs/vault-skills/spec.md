## ADDED Requirements

### Requirement: The server instructions ask for a fitting skill on every turn

The server instructions SHALL ask the agent to read and follow a listed skill that fits a turn before it answers, on any turn of the conversation.
That sentence SHALL sit within the first 512 characters of the instructions, because a chat client that loads no skills of its own reads the instructions and may weigh only their start.
The catalogue SHALL still be sent once per conversation, and a later turn that holds it SHALL NOT be pointed at it again: the instructions carry the rule for those turns.
Delivery SHALL grant no authority: the agent decides whether a skill fits.

#### Scenario: A later turn in a client that loads no skills of its own

- **WHEN** a tool-only client received the catalogue on an earlier turn, and a later turn asks for a message in the user's name that a listed skill covers
- **THEN** the server instructions that the client read at connection ask it to read and follow that skill before it answers
- **AND** the recall response for that turn does not list the catalogue again

#### Scenario: The rule survives a client that reads only the start of the instructions

- **WHEN** a client keeps only the first 512 characters of the server instructions
- **THEN** the sentence that asks for a fitting skill is inside them
