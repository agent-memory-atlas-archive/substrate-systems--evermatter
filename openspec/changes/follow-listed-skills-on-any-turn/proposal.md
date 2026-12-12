# Proposal

## Why

A recall lists the user's own skills once per conversation, with a pointer to check them on that turn. Two gaps remain for a chat client that loads no skills of its own:

- The server instructions, the one text such a client reads on every turn, say nothing about skills. On a later turn the catalogue is `unchanged` and no pointer is sent, so nothing asks the agent to open a skill that fits that turn.
- A catalogue summary is the first sentence of a skill's description. An owner who names a covered case only in a later sentence hides it from that client, and nothing tells the owner so.

## What Changes

- **The server instructions carry the skill rule.** One sentence asks the agent to read and follow a listed skill that fits any turn before it answers. It sits within the first 512 characters, and the instructions stay within their 900-character bound.
- **The learning instruction carries the skill rule too.** The user's own instruction text, which setup writes into CLAUDE.md or AGENTS.md and the guides give as custom instructions for ChatGPT and claude.ai, gains one sentence: the user's Evermatter keeps skills, and on every turn a listed skill that fits is read and followed before the agent writes anything the user sees, or the agent says it could not read it. Agents act on a request that arrives as the user's instruction more reliably than on server text, and custom instructions reach every turn of every client.
- **The authoring guide says where the trigger goes.** The shipped guide and the core skill tell the owner to put every kind of task a skill covers in the description's first sentence, because a recall lists only that sentence.

The catalogue, its once-per-conversation delivery and `skill_check` are unchanged.

## Capabilities

### Modified Capabilities

- `vault-skills`: the server instructions ask for a fitting skill on every turn.
- `agent-memory-onboarding`: the learning instruction asks for a fitting skill on every turn and for a report when it cannot be read.

## Impact

- `src/evermatter/server.py` (`SERVER_INSTRUCTIONS`).
- `src/evermatter/prominence.py` (`LEARNING_INSTRUCTION`) and its guide copies in `docs/`. Existing installs pick up the new text when setup or the instruction migration runs again.
- `src/evermatter/_scaffold/_Schema/SKILL.md` and `references/skill-authoring.md`, with their regenerated copies.
- No stored data, tool schema or discovery fingerprint changes.
