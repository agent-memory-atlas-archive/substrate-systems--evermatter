# Proposal

## Why

A recall lists the user's own skills once per conversation, with a pointer to check them on that turn. Two gaps remain for a chat client that loads no skills of its own:

- The server instructions, the one text such a client reads on every turn, say nothing about skills. On a later turn the catalogue is `unchanged` and no pointer is sent, so nothing asks the agent to open a skill that fits that turn.
- A catalogue summary is the first sentence of a skill's description. An owner who names a covered case only in a later sentence hides it from that client, and nothing tells the owner so.

## What Changes

- **The server instructions carry the skill rule.** One sentence asks the agent to read and follow a listed skill that fits any turn before it answers. It sits within the first 512 characters, and the instructions stay within their 900-character bound.
- **The authoring guide says where the trigger goes.** The shipped guide and the core skill tell the owner to put every kind of task a skill covers in the description's first sentence, because a recall lists only that sentence.

The catalogue, its once-per-conversation delivery and `skill_check` are unchanged.

## Capabilities

### Modified Capabilities

- `vault-skills`: the server instructions ask for a fitting skill on every turn.

## Impact

- `src/evermatter/server.py` (`SERVER_INSTRUCTIONS`).
- `src/evermatter/_scaffold/_Schema/SKILL.md` and `references/skill-authoring.md`, with their regenerated copies.
- No stored data, tool schema or discovery fingerprint changes.
