# Proposal

## Why

A recall lists the user's own skills once per conversation, with a pointer to check them on that turn. Two gaps remain for a chat client that loads no skills of its own:

- The server instructions, the one text such a client reads on every turn, say nothing about skills. On a later turn the catalogue is `unchanged` and no pointer is sent, so nothing asks the agent to open a skill that fits that turn.
- A catalogue summary is the first sentence of a skill's description. An owner who names a covered case only in a later sentence hides it from that client, and nothing tells the owner so.

## What Changes

- **The server instructions carry the skill rule.** One sentence asks the agent to read and follow a listed skill that fits any turn before it answers. It sits within the first 512 characters, and the instructions stay within their 900-character bound.
- **A skills instruction in the user's own words.** Evermatter ships a short instruction, kept apart from the learning instruction: the user's Evermatter keeps skills, and a listed skill that fits, on this turn or an earlier one, is read and followed before the agent writes anything the user sees, or the agent says it could not read it. Setup places it first in CLAUDE.md or AGENTS.md at every level; the learning instruction follows only at levels that save on their own. The guides give it as the first custom-instruction block for ChatGPT and claude.ai. Custom instructions reach every turn of every client, and a user who trims a full field cuts the text below it first.
- **The authoring guide says where the trigger goes.** The shipped guide and the core skill tell the owner to put every kind of task a skill covers in the description's first sentence, because a recall lists only that sentence.

The catalogue, its once-per-conversation delivery and `skill_check` are unchanged.

## Capabilities

### Modified Capabilities

- `vault-skills`: the server instructions ask for a fitting skill on every turn.
- `agent-memory-onboarding`: a skills instruction, placed by setup at every level and given in the guides.

## Impact

- `src/evermatter/server.py` (`SERVER_INSTRUCTIONS`).
- `src/evermatter/prominence.py` (`SKILLS_INSTRUCTION`, `user_instruction`), `setup_wizard.py`, `client_config.py` (line endings of a multi-line block) and the guide copies in `docs/`. Existing installs get the text when setup runs again; pasted copies change only when the user pastes again.
- `src/evermatter/_scaffold/_Schema/SKILL.md` and `references/skill-authoring.md`, with their regenerated copies.
- No stored data, tool schema or discovery fingerprint changes.
