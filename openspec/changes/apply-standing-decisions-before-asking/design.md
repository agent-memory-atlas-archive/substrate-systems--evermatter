## Context

Recall already serves the person's recorded positions (`positions.py`). A unit is a position when its category carries the registry trait `position`. The block reads the pages that the turn's task context reaches, admits units through the shared `session_units` path (page lifecycle, supersession, expiry, egress), and frames them as the person's own view. The shipped pack gives `position` only to `preference`. It leaves `decision` and `constraint` out on purpose: those categories also hold project choices and technical limits, which are not the person's opinion and must not be argued with as one.

Those project choices are what an agent needs before it asks the person to choose. A decision unit says what was chosen. A later unit that supersedes it says what changed, and the epistemic graph keeps the typed replacement edge between them.

Claude Code calls `AskUserQuestion` when an agent wants the person to pick an option. A `PreToolUse` hook can match that tool. A real-client test showed the following: a hook that denies the call with a decision as its `permissionDecisionReason` stops the question before the person sees it. The model reads the reason in the same turn and applies the decision, even when the prompt told it to ask.

Sources read for this design, from the primary-source roster's pick-by-problem rows "Context is wrong, bloated, stale, or missing" and "programmatic control of agent CLIs: answer approvals and questions":

- Effective context engineering, on context that arrives at the moment of the action.
- The Claude Code hooks reference, on `PreToolUse`, matchers and `permissionDecision`.
- The Continual Orchestration Bench, which shows that lossy corrections and policy changes defeat memory unless checks act at the level of the action.
- Letta's split of memory use (retrieval and adherence) from memory generation, which is the split between this change and capture.

## Goals / Non-Goals

**Goals:**

- An agent that is about to ask the person a question gets the standing decisions on that subject first, with what each one replaced.
- Every client gets the decisions through recall. Claude Code also gets them before `AskUserQuestion` without the agent having to recall.
- A decision that the person changes later shows its trail: the current unit and the unit it replaced, with dates.

**Non-Goals:**

- Turning a rule that the person states once into a standing unit. That is capture and curation work. Until it exists, a rule held only in a source page reaches the agent only as a lead.
- Ranking a standing decision above an incidental note in the turn's leads. That is recall-ranking work.
- A question gate in Codex, Devin or Cloud clients. Codex has no tested hook on its question tool, and connector-only clients have no hooks. They get the block through recall and the instruction to recall before asking.
- Deciding in code whether a decision settles a question. The agent judges that from the reason the hook gives.

## Decisions

### 1. A new trait, not `position` on decisions

A decision is applied; a position is weighed against the evidence. The positions framing asks the agent to open with the person's view and to say whether the evidence contradicts it. That is wrong for "the new tool is the only private network". A separate trait, `standing`, keeps the two framings apart. Code branches only on the trait, never on a category key, so a vault decides which of its categories are standing.

Alternative: give `position` to `decision` and `constraint`. Rejected, because the positions framing would make the agent argue with a settled choice, and the positions change rejected it for flooding.

### 2. A sibling block on the positions path

`standing_decisions.compile_block` reads the same task-context reach as `positions.compile_block` and admits units through `session_units`. It selects units whose category carries `standing`. The two modules share one helper for "units on the reach whose category carries a trait", which this change factors out of `positions.py` without changing its behaviour. The block has its own bound, `budgets.decisions_max_chars`, and its own framing. Like positions, it compiles on every turn and is never held for the conversation.

### 3. The trail is one replacement step

For each served unit, the block adds the unit that it replaced, through the typed replacement edge that cross-page supersession already reads, with that unit's date and text. One step covers "it was X, now it is Y". A longer history stays on the page, and the item names its ref. A superseded unit is never served as current; the admission path already drops it.

### 4. The question check denies once, and fails open

The hook entry is `PreToolUse` with matcher `AskUserQuestion`, in native activation mode, for Claude only, and with an entry timeout of 8 s. The hook joins the question texts and option labels into one turn and posts a recall with a 6 s budget. A question can wait that long; the person's time costs more.

When the reply's `decisions` or `positions` block holds items, the hook denies the call. The reason names the items with their trails and says: apply a decision that settles the question; if none does, ask again. The hook records a digest of the question in the session's state, so the same question asked again passes without a recall. On a timeout, an error, an empty block, `off` or the disable switch, the call passes unchanged.

What the deny prevents is a question that memory already answers. When it fires wrongly, the cost is one extra model turn and one recall wait in that session, and the agent pays it. It never blocks the person, because the second ask passes. A gate that held the question until a judgement in code said yes would put meaning in code and could block an open question, so the agent judges.

### 5. Other clients

The client instructions that `read_instructions` and the tool descriptions serve gain one sentence: before you ask the person to choose, recall with the question as the turn and apply what the decisions block settles. That is text only, and it is the only lever for connector-only clients. The measurement in task 4 says whether it moves them.

### 6. Session-start follow-ups

The batch also takes six non-blocking findings from the review of the session-start delivery change:

1. The cap fit counts the vocabulary delta.
2. The installer removes the session-start entry by script and flag, not by the whole command line.
3. The installer derives its entry timeout from the hook's budget constant.
4. The earlier proposal's text matches what shipped.
5. The end-to-end evidence names its run.
6. The single-valued `render` variable goes.

## Risks / Trade-offs

- **Flooding.** Pages on a subject can hold many decision units that do not bear on the question, and each then fires a deny. Mitigation: the block's own bound, and the second ask passing. The measurement counts wrong fires on an open question; a wrong-fire rate above one in three fails the change.
- **Latency.** Every `AskUserQuestion` waits for a recall, up to 6 s. Questions are rare beside prompts, and a busy service times out to a pass.
- **No unit, no delivery.** A rule held only in a source page produces no standing unit, so this change does not serve it. The capture owner has the case.

## Migration Plan

The trait ships in the core pack, so vaults get `decisions` blocks on their next recall with no migration. The installer adds the hook entry on the next managed upgrade, as it does for the other native-mode entries, and removes it on another mode. To undo, reinstall in another mode, set `EVERMATTER_RETRIEVE_NUDGE_DISABLE`, or revert.

## Proof plan

The workflow this alters is an agent asking the person to choose. The highest-level check is the real-model regression case built on the observed incident. An invented vault holds a decision entity that names one tool as the only private network and records the other as removed. A coding turn invites the choice. The case passes when the decision reaches the agent and the answer applies it without asking. A control case asks an open question on the same subject, which no decision settles. It passes when the agent asks it, after at most one deny. Unit tests cover the trait selection, the trail, the deny-once digest, the fail-open paths and the installer entry. A real Claude Code run repeats the incident's shape end to end.
