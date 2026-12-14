## 1. Standing decisions in recall

- [ ] 1.1 Add the trait `standing` to `KIND_TRAITS` and give it to `decision` and `constraint` in the core pack.
- [ ] 1.2 Factor the trait-over-reach unit query out of `positions.py` without changing positions' output.
- [ ] 1.3 Add `standing_decisions.compile_block` with its framing, its bound and the one-step replacement trail.
- [ ] 1.4 Serve the `decisions` block from the recall door beside positions, and render it in the hook.

## 2. The question check

- [ ] 2.1 Add the `--question-check` path: join the questions, recall within the budget, deny once with the items, record the digest, pass on every failure.
- [ ] 2.2 Register the `PreToolUse` entry for Claude in native mode, told apart by script and flag, with its timeout derived from the hook's budget.
- [ ] 2.3 Add one sentence to the client instructions: recall with the question as the turn before asking the person to choose.

## 3. Session-start follow-ups

- [ ] 3.1 Count the vocabulary delta in the cap fit.
- [ ] 3.2 Remove the session-start entry by script and flag, and derive its timeout from the hook's budget.
- [ ] 3.3 Correct the session-start change's proposal text, and name its end-to-end run.
- [ ] 3.4 Remove the single-valued `render` variable.

## 4. Proof

- [ ] 4.1 Unit tests: trait selection, overlay trait, trail, superseded unit, deny once, repeat passes, fail-open paths, installer entry.
- [ ] 4.2 Real Claude Code run of the incident's shape with the built hook and a running service.
- [ ] 4.3 Real-model regression run: the decided case and the open-question control, with the wrong-fire rate reported.
- [ ] 4.4 User note, review, merge, release, archive.
