## ADDED Requirements

### Requirement: The hook checks a question against standing decisions before the person sees it
In Claude Code native activation mode, the retrieve hook SHALL run on `PreToolUse` for `AskUserQuestion` and, when the session's activation packets carried a `standing_rules` block, recall with the questions and option labels as the turn, within `QUESTION_CHECK_BUDGET_SECONDS`. It SHALL deny the call when the reply's `standing_rules` block holds an item with `shares_turn_terms: true`, at most once per user prompt. Every failure SHALL let the question pass.

#### Scenario: A decided question is held back once
- **WHEN** an agent asks a question and the reply's `standing_rules` block holds an item that bears on it
- **THEN** the hook denies the call with the items that share terms with the question, and the units they replaced, as the reason
- **AND** the reason asks the agent to name the decision it applies, and to ask again when none settles the question or the person is revisiting it

#### Scenario: A second question in the same prompt passes
- **WHEN** the hook has denied a question since the last user prompt
- **THEN** the next question passes without a recall

#### Scenario: A position or an unrelated standing unit does not trigger the check
- **WHEN** the reply serves recorded positions, or standing items none of which bears on the question
- **THEN** the call passes unchanged

#### Scenario: An older service costs no wait
- **WHEN** no activation packet in the session carried a `standing_rules` block
- **THEN** the call passes at once, without a recall

#### Scenario: A failure lets the question pass
- **WHEN** the recall times out or errs, or the effective level is `off`, or the disable switch is set
- **THEN** the call passes unchanged

### Requirement: The installer registers the question check for Claude
In native activation mode for Claude, the installer SHALL add one `PreToolUse` entry with matcher `AskUserQuestion`, the flag `--question-check` in `command` and `commandWindows`, and a timeout derived from `QUESTION_CHECK_BUDGET_SECONDS`. It SHALL tell the entry apart by script name and flag, and SHALL remove it when another mode is installed.

#### Scenario: One entry after two installs
- **WHEN** the hooks are installed twice in native mode
- **THEN** the settings hold one question-check entry and the hook check passes

#### Scenario: Another mode removes the entry
- **WHEN** the hooks are installed in another mode afterwards
- **THEN** the settings hold no question-check entry
