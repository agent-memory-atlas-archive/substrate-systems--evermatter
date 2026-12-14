## ADDED Requirements

### Requirement: The hook checks a question against standing decisions before the person sees it
In Claude Code native activation mode, the retrieve hook SHALL run on `PreToolUse` for `AskUserQuestion`, recall with the questions and option labels as the turn within 6 s, and deny a question once when the reply holds a decision or position. Every failure SHALL let the question pass.

#### Scenario: A failure lets the question pass
- **WHEN** the recall errs, or the effective level is `off`, or the disable switch is set
- **THEN** the call passes unchanged

#### Scenario: A decided question is held back once
- **WHEN** an agent asks a question and recall serves a standing decision on its subject
- **THEN** the hook denies the call with the decisions and positions served and their trails as the reason
- **AND** it records a digest of the question for the session

#### Scenario: The same question asked again passes
- **WHEN** the agent asks the same question again in that session
- **THEN** the call passes without a recall

#### Scenario: An open question passes
- **WHEN** recall serves no decision and no position for the question
- **THEN** the call passes unchanged

#### Scenario: A slow service never blocks a question
- **WHEN** the recall does not answer within the budget
- **THEN** the call passes unchanged

### Requirement: The installer registers the question check for Claude
In native activation mode for Claude, the installer SHALL add one `PreToolUse` entry with matcher `AskUserQuestion`, the flag `--question-check` in `command` and `commandWindows`, and a timeout derived from the hook's budget. It SHALL tell the entry apart by script name and flag, and SHALL remove it when another mode is installed.

#### Scenario: One entry after two installs
- **WHEN** the hooks are installed twice in native mode
- **THEN** the settings hold one question-check entry and the hook check passes

#### Scenario: Another mode removes the entry
- **WHEN** the hooks are installed in another mode afterwards
- **THEN** the settings hold no question-check entry
