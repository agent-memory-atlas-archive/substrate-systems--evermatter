# Tasks

## 1. Delivery

- [x] 1.1 Add the skill sentence to `SERVER_INSTRUCTIONS` within the first 512 characters, keeping the 900-character bound and every existing rule.
- [x] 1.2 Tell owners, in the authoring guide and the core skill, to put every covered kind of task in the description's first sentence.

## 2. Proof

- [ ] 2.1 Add a test that fails when the skill sentence leaves the first 512 characters of the instructions.
- [ ] 2.2 Replay a two-turn drafting case on a client that sees only the MCP server: the drafting request comes on the second turn, with the catalogue held. Compare main and this change.
