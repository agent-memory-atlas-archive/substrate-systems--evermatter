## 1. The question check (after the recall-accuracy change that defines `standing` on leads merges)

- [ ] 1.1 Add the `--question-check` path: skip unless the session's activation packets advertised the marker (kept across `unchanged` replies; added to the packet here if the recall-accuracy change does not), join the questions and option labels, recall within `QUESTION_CHECK_BUDGET_SECONDS` (door budget plus 1 s), deny when a served lead carries a standing unit, and pass on every failure.
- [ ] 1.2 Record a deny in the session's state, and clear it on the next `UserPromptSubmit`.
- [ ] 1.3 Register the `PreToolUse` entry for Claude in native mode, told apart by script and flag, with its timeout derived from the budget.
- [ ] 1.4 Add one sentence to the client instructions: recall with the question as the turn before asking the person to choose.

## 2. Session-start follow-ups (after that change merges)

- [ ] 2.1 Count the vocabulary delta in the cap fit.
- [ ] 2.2 Remove the session-start entry by script and flag, and derive the entry timeouts from the hook's budget constants.
- [ ] 2.3 Correct the session-start change's proposal text, and name its end-to-end run.
- [ ] 2.4 Remove the single-valued `render` variable.

## 3. Proof

- [ ] 3.1 Unit tests: deny on a standing unit, no deny on a position, the per-prompt reset, the fail-open paths, the installer entry.
- [ ] 3.2 Move the regression fixture's decision to a `[decision]` observation on a compiled note, among a dozen other standing units on the subject.
- [ ] 3.3 Real-model run of four cases: decided, open question, revisited decision, decided with hooks disabled; report the wrong-fire rate; more than one wrong fire in ten open-question runs fails the change.
- [ ] 3.4 Real Claude Code run of the incident's shape once the standing marker ships.

## 4. Delivery

- [ ] 4.1 User note, full blind review, merge, release, archive.
- [ ] 4.2 After release, count denies and re-asks with the transcript reader; above the wrong-fire line, stop registering the entry in the next release.
