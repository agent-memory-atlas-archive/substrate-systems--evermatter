## Why

A person states a decision once, such as "Remove the old network tool; the new one is the only private network on every machine". Later, an agent working on that subject asks the person to choose between the two tools. Memory held the answer, but it did not reach the agent when it built the question. The person then has to restate a decision that memory already keeps.

Four things have to hold for the decision to reach the agent at that moment:

1. The decision is saved as a standing unit, with the unit it replaced.
2. Recall marks that unit as standing and serves it with its trail, ranked above incidental notes on the subject.
3. Recall finishes in time.
4. The agent recalls before it asks.

Other changes own the first three: capture owns the first, recall accuracy the second and recall latency the third. This change owns the fourth. On its own it does not prevent the incident; it closes the last step once the others land.

## What Changes

- In Claude Code native activation mode, the retrieve hook adds a `PreToolUse` entry for `AskUserQuestion`. Before a question reaches the person, the hook recalls with the question as the turn. When recall's `standing_rules` block holds a unit that bears on the question, the hook denies the question with those units and what they replaced as the reason. The reason asks the agent to apply a decision that settles the question and to tell the person which one it applied. It also asks the agent to ask again when no decision settles the question, or when the person is revisiting that decision. The hook denies at most once per user prompt.
- The client instructions that every client reads tell the agent to recall with the question as the turn before it asks the person to choose. This is the lever for Codex, Devin and Cloud clients, which have no such hook.
- Six follow-ups from the review of the session-start delivery change join this batch.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `retrieve-inject-hook`: the question check before `AskUserQuestion`, its installer entry, and the session-start follow-ups.

## Impact

- The retrieve hook, its installer and the client instructions.
- The check reads the `standing_rules` block that the recall-accuracy change adds to recall, and is built after that change merges. Against a service that does not advertise the marker, every question passes at once.
- A question waits up to 7 s for the recall. A wrongly fired deny can make the agent act on the wrong decision before its note tells the person which decision it applied, so the person may have to undo that action.
