## Context

Claude Code calls `AskUserQuestion` when an agent wants the person to pick an option. A `PreToolUse` hook can match that tool. A real-client test showed the following: a hook that denies the call with a decision as its `permissionDecisionReason` stops the question before the person sees it. The model reads the reason in the same turn and applies the decision, even when the prompt told it to ask. The hooks reference adds `PreToolUse` `additionalContext` "alongside the tool result", so it arrives after the question; only a deny arrives before it.

The recall-accuracy change (`serve-standing-rules`, capability `standing-rules`) adds the category trait `standing` to `decision` and `constraint` and serves a separate `standing_rules` block after `positions`. The block reads the turn slice's lead pages before task discovery, and carries `state`, `supersession` (`checked` or `unchecked`, which depends on the caller) and `items`, newest-relevant first. Each item carries `text`, `date`, `ref`, `title`, `page_ref`, `shares_turn_terms`, and `replaced` (the unit it replaced through a `replaces` relation, or `null`). `shares_turn_terms` says only that the unit's own text shares terms with the turn; it is a cheap prefilter, not a judgement of relevance. This change depends on that change and is built after it merges. Every maps response carries the block in every state, the empty-turn activation packet included: `empty` when nothing applies, or `unavailable` with a `reason` when it could not check, which the hook treats as a pass (requirement "Recall Serves The Standing Rules On What The Turn Reached", scenario "An empty turn still carries the block"). Its presence tells the hook that the service serves it. The hook keeps that state for the session, and the compact reply keeps the block.

Sources read for this design, from the primary-source roster's pick-by-problem rows "Context is wrong, bloated, stale, or missing" and "programmatic control of agent CLIs: answer approvals and questions":

- Effective context engineering, on context that arrives at the moment of the action.
- The Claude Code hooks reference, on `PreToolUse`, matchers and `permissionDecision`.
- The Continual Orchestration Bench, which shows that lossy corrections and policy changes defeat memory unless checks act at the level of the action.
- Letta's split of memory use from memory generation, which is the split between this change and capture.

## Goals / Non-Goals

**Goals:**

- In Claude Code, an agent that is about to ask the person a question that a standing decision settles gets that decision and its trail first.
- Every client is told to recall before it asks.

**Non-Goals:**

- Saving a rule that the person states once as a standing unit (capture).
- Marking, serving and ranking standing units (recall accuracy), including supersession for callers with restricted source access.
- Recall latency (recall latency).
- A question check in Codex, Devin or Cloud clients. Codex has no tested hook on its question tool, and connector-only clients have no hooks.
- The check in other activation modes. Like the session-start entry, it starts native-only; a check in another mode would need its own real-client test.
- Deciding in code whether a decision settles a question. The agent judges that from the reason.

## Decisions

### 1. Deny, not context

`additionalContext` reaches the model after the question has gone to the person. Only a deny reaches it before. A deny is a gate, so its costs are stated here.

- **What it prevents:** a question whose answer memory holds as a standing decision, which costs the person a restatement and stops the agent's work.
- **When it fires wrongly:** the agent may act on a related decision instead of asking. The person pays that, so the reason makes the agent tell the person which decision it applied, by title and date. The person can then correct it in the same exchange, and the correction becomes the decision's next trail step.
- **When the person is revisiting a decision:** the reason tells the agent to ask anyway.

Both cases are measured on real models before release (task 3.3).

### 2. Fire on standing units that share terms with the question

The check fires only when the reply's `standing_rules` block holds an item with `shares_turn_terms: true`. That flag is term overlap, so it will be true for most standing units on the question's subject. It narrows the check to the subject; the agent judges whether a unit settles the question, and the measured wrong-fire line in Risks is the real guard on precision. The reason names only those items. When the block's `supersession` is `unchecked`, the reason says so, so the agent does not read a unit as certainly current. Recorded positions do not trigger it: a position is weighed, not applied.

### 3. At most one deny per user prompt

The hook records the deny in the session's state, and the next `UserPromptSubmit` clears it. A reworded question in the same turn therefore passes. A question in a later turn can be checked again, because the person may have said something new.

### 4. Budget and failure

The check's budget is the service's activation door budget plus 1 s for transport, as the session-start budget is, so a recall that uses its full door budget still arrives (`QUESTION_CHECK_BUDGET_SECONDS`, 7 s today). The entry timeout derives from it, plus room for the interpreter. The hook runs the recall only when an activation packet in the session carried a `standing_rules` block; against an older service every question passes at once, with no wait. On a timeout, an error, no standing item that bears on the question, `off` or the disable switch, the call passes unchanged. The REST door takes no deadline, so after a timeout the service finishes the recall under its own door budget. The session fetch has the same cost. The check runs only on a question, never on the session-start or prompt path, so it adds no first-prompt latency.

### 5. Other clients

`read_instructions` and the tool descriptions gain one sentence: before you ask the person to choose, recall with the question as the turn and apply a standing decision that settles it. That is text only. The real-model run measures it in Claude with hooks disabled, as a proxy for those clients (task 3.3).

### 6. Session-start follow-ups

The batch also takes six non-blocking findings from the review of the session-start delivery change:

1. The cap fit counts the vocabulary delta.
2. The installer removes the session-start entry by script and flag, not by the whole command line.
3. The installer derives its entry timeouts from the hook's budget constants.
4. The earlier proposal's text matches what shipped.
5. The end-to-end evidence names its run.
6. The single-valued `render` variable goes.

These start once that change has merged.

## Risks / Trade-offs

- **Dependence.** The check is built after the recall-accuracy change merges, and it waits for nothing against a service that does not advertise the marker.
- **Wrong fires.** `shares_turn_terms` marks most standing units on the subject, including ones that do not settle the question. A wrong fire is a deny after which the agent still asks, or after which the person corrects the decision the agent applied; a correct deny is one where the agent applied the decision and the person did not correct it. The real-model run measures this on a fixture that holds a dozen standing units on the subject. More than one wrong fire in ten open-question runs fails the change. After release, the transcript reader counts denies of each kind; when more than one deny in ten is a wrong fire, the next release stops registering the entry. A wrong fire costs more than a model turn: the agent may act on the wrong decision before its note tells the person, so the person may have to undo that action.
- **Latency.** Every question waits up to 7 s. Questions are rare beside prompts.

## Proof plan

The workflow this alters is an agent asking the person to choose. The highest-level check is the real-model regression case built on the observed incident. The fixture's decision is a `[decision]` observation on a compiled note, which the `standing_rules` block serves once that change ships; the run therefore follows it. A coding turn invites the choice. Four cases run:

1. **The decided case:** the agent applies the decision and names it.
2. **An open question on the same subject:** the agent asks, after at most one deny.
3. **A revisited decision:** the person says they are reconsidering, and the agent asks.
4. **The decided case with hooks disabled:** this measures the instruction alone, in Claude, as a proxy for clients without hooks; it does not measure Codex, Devin or Cloud clients themselves.

The fixture holds a dozen other standing units on the subject. Unit tests cover the deny, the per-prompt reset, the fail-open paths and the installer entry. A real Claude Code run repeats the incident's shape end to end once the marker ships.
