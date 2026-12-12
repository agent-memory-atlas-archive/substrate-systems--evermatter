# Tasks

## 1. Delivery

- [x] 1.1 Add the skill sentence to `SERVER_INSTRUCTIONS` within the first 512 characters, keeping the 900-character bound and every existing rule.
- [x] 1.2 Tell owners, in the authoring guide and the core skill, to put every covered kind of task in the description's first sentence.

- [x] 1.3 Compile the skills listing before the turn stages, and add `turn_items` after them only for an overflowing listing.
- [x] 1.4 Ship a skills instruction apart from the learning instruction; setup places it at every level, the guides give it first.

## 2. Proof

- [ ] 2.1 Add a test that fails when the skill sentence leaves the first 512 characters of the instructions.
- [ ] 2.2 Replay a two-turn drafting case on a client that sees only the MCP server: the drafting request comes on the second turn, with the catalogue held. Compare main and this change.
- [x] 2.3 Add a test that a recall whose turn stages run out of time still lists the skills.
- [ ] 2.4 Replay the drafting cases on the MCP-only client with the arm's learning instruction as the user's custom instructions, before and after.
