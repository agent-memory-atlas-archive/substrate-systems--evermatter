## Why

A person states a decision once, such as "Remove the old network tool; the new one is the only private network on every machine". Later, an agent working on that subject asks the person to choose between the two tools. Memory held the answer, but it never reached the agent when it built the question. The person then has to restate a decision that memory already keeps, and the agent's work stops on a question that has an answer.

Two things fail. Memory serves no decision when the agent is about to ask. And when a decision is served, it is mixed into the turn's leads, which recall does not check for relevance. So the agent cannot tell a standing decision from an incidental note on the same subject. Each correction also has to stay visible: when the person changes a decision later, the agent must see the current decision and the one it replaced.

## What Changes

- The vocabulary registry gains the category trait `standing`, which the core `decision` and `constraint` categories carry. A unit whose category carries it stays in force until a replacement supersedes it. A vault can add the trait to another category in its overlay.
- Recall serves a `decisions` block beside the recorded positions block. The block holds the standing units on the pages the turn's task context reaches, under the same admission, supersession and egress rules as positions. Each item carries the unit it replaced, if any, with its date. The block's framing asks the agent to apply a decision that settles the turn and to ask only about what it leaves open.
- In Claude Code, the retrieve hook adds a `PreToolUse` entry for `AskUserQuestion` in native activation mode. Before a question reaches the person, the hook recalls with the question as the turn. When the `decisions` or recorded positions block is not empty, the hook denies the question once and gives those items as the reason. The agent then applies a decision that settles the question, or asks again; the same question asked again in that session passes.
- The client instructions that every client reads tell the agent to recall with the question as the turn before it asks the person to choose. This is the lever for Codex, Devin and Cloud clients, which have no such hook today.
- Six follow-ups from the review of the session-start delivery change join this batch.

## Capabilities

### New Capabilities

- `standing-decisions`: the `standing` trait, the `decisions` block and its replacement trail.

### Modified Capabilities

- `retrieve-inject-hook`: the question check before `AskUserQuestion`, and the session-start follow-ups.

## Impact

- `src/evermatter/semantic_kinds.py`, the core vocabulary pack, a new `src/evermatter/standing_decisions.py` built on `session_units`, the recall door that compiles positions, the retrieve hook and its installer, and the client instructions.
- An agent that asks a settled question gets one denied attempt and the decision. An agent that asks an open question waits for one recall, bounded by the hook's budget.
- This change serves decisions that memory already holds as units of a standing category. Turning a rule that the person said once into such a unit is capture work, and ranking it above incidental notes is recall work; other programmes own both.
