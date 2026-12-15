## Why

The ChatGPT Personal Plugin attestation (`deploy/chatgpt/personal-plugin-contract.json`) holds two copies of the pending tool-surface digest. No generator writes them. Every change that moves the tool surface, and every merge of `main` into a branch that moved it, must copy the new digest into both fields by hand. A missed copy fails the connector guardrail tests only after the branch is pushed and reviewed. On a long-lived branch the copy recurs at each merge, and on 2026-12-14 a merge left the stale value in place.

Merging `main` into such a branch also conflicts on the generated plugin bundles. Choosing one side's bytes for a generated file, or for a hand-authored file, drops the other side's change, and the generator checks pass on a working tree that holds rebuilt files the commit does not.

## What Changes

- `scripts/dump-tool-schemas.py` keeps both pending digest fields equal to the new tool-surface fingerprint while the attestation already awaits a refresh (`refresh_required` is true).
- When the attestation says registered, the script leaves it unchanged and prints the rollout acknowledgement to record, as before. The registered digest is never written by a script.
- The design records the merge procedure for a branch that moves generated artefacts: resolve hand-authored files hunk by hunk, regenerate every generated output, stage it, and run the generator checks on a clean tree.

## Capabilities

### Modified Capabilities

- `command-surface`: the tool-surface generator keeps an awaiting attestation's pending digest current.

## Impact

- `scripts/dump-tool-schemas.py`.
- `deploy/chatgpt/personal-plugin-contract.json` changes only when its pending digest is stale.
- No runtime code, tool schema or client-visible behaviour changes.
