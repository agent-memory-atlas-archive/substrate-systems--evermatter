## Context

- `scripts/dump-tool-schemas.py` writes the MCP schema fixtures and `src/evermatter/tool_surface_contract.json`, whose `sha256` is the tool-surface fingerprint.
- `deploy/chatgpt/personal-plugin-contract.json` attests what the ChatGPT Personal Plugin was last verified against. `registered_tool_surface_sha256` is the verified digest. `pending_tool_surface_sha256` and `records_pending_acceptance.pending_tool_surface_sha256` name the surface awaiting a refresh.
- `tests/test_connector_guardrails.py` requires, when the registered digest differs from the fingerprint, `refresh_required` true and both pending fields equal to the fingerprint.
- The generator's docstring kept the attestation out of the script entirely, so the pending copy was manual even when the file already said a refresh was due.
- The plugin bundles under `plugins/cloud/generated/` and `src/evermatter/_plugins/` are binary and conflict on most merges of `main`. `scripts/cloud-plugin.py build` rebuilds them; `scripts/cloud-plugin.py check` compares them with their sources in the working tree.

## Goals / Non-Goals

**Goals**
- Remove the hand copy of the pending digest.
- Keep the deliberate acknowledgement when a registered surface first changes.
- Make a merge of `main` into a branch that moves generated artefacts keep both sides.

**Non-Goals**
- Writing the registered digest, or any verification evidence. Only a verified connector refresh attests those.
- Changing the guardrail test, the attestation's fields or the tool surface.
- A new merge tool or Git merge driver.

## Decisions

### D1: The generator keeps an awaiting attestation's pending digest current

When `refresh_required` is true, `dump-tool-schemas.py` sets both pending fields to the fingerprint it just wrote and serialises the file in its existing format (two-space indent, LF, trailing newline). The file then changes only when a field was stale.

When `refresh_required` is false, the script writes nothing to the attestation. A surface change after a verified refresh still fails the guardrail test until someone records the rollout acknowledgement, which is the control that test exists for.

*Alternative rejected:* write the pending fields unconditionally. That would also flip a registered attestation to awaiting, silently acknowledging a rollout nobody planned.

*Alternative rejected:* derive the pending digest in the test instead of storing it. The deploy step reads the stored file, so the copy must stay in the file.

### D2: Merging `main` into a branch that moves generated artefacts

1. Resolve a wholly generated file (a bundle zip, `plugins/cloud/generated/release.json`, a deployed copy under `plugins/`) to either side; the next step overwrites it.
2. Resolve a hand-authored file, including skill text under `src/evermatter/_scaffold/`, hunk by hunk with `git merge-file`, never by taking one side's whole file.
3. Run every generator: skill contract, tool schemas, cloud plugin build, skill packaging and capabilities.
4. Stage every file the generators changed, then commit.
5. With `git status --porcelain` empty, run the generator checks and the connector guardrail tests.
6. Before pushing, compare each non-generated file either side changed with a three-way merge of its masked base, ours and theirs, and expect no difference.

Step 5 is the step that matters: a generator check on a dirty tree reads the rebuilt files, not the commit.

*Alternative rejected:* a custom Git merge driver that regenerates. It would run generators inside `git merge`, which needs the project environment on every clone, and it adds tooling a five-step procedure covers.

## Risks / Trade-offs

- [The attestation's format changes] → D1 reads and writes with `json`; a format drift shows as a whole-file diff in review.
- [D2 is procedure, not enforcement] → CI's guardrail and cloud-plugin tests still fail a commit whose generated files drift; D2 moves that failure before review.
