## 1. Trait

- [ ] 1.1 Add `standing` to `KIND_TRAITS` and give it to the categories `decision` and `constraint` and the kinds `decision` and `constraint` in the core packs.
- [ ] 1.2 Test that a vault category declared `standing` by a reviewed save carries the trait, and that an undeclared category does not.

## 2. Block

- [ ] 2.1 Build `standing_rules.py`: query and admission over the slice items' paths, stance and profile exclusion, `position` units left out, row cap, ranking without the page title, `shares_turn_terms`, the bounded fill, states and reasons, terminal pinning.
- [ ] 2.2 Add the one-step same-page trail from the pairs `annotate` resolves (exposed, not copied), identifying the predecessor by its pair and taking it from `admit`'s output before `current`; count it against the page's text bound; decide the block at the terminal guard with `positions`' guard, shared by block name, with a prose-count parameter and the block's own empty-maker; put served predecessors in `served`; pin every outcome, fault and `slice_off` included.
- [ ] 2.7 Give `session_units.admit` two opt-in choices, leaving other callers untouched: keep units unretired when replacement coverage is unproven, and return the same-page pairs `annotate` resolves beside its items; serve them as `unchecked` with reason `replacement_unproven`.
- [ ] 2.8 Record the block's refs in the served-context record, add the block to the next-action cut list, and teach the scaffold's `recall.md` and `vocabulary.md` the trait and the block.
- [ ] 2.3 Share the ranking and fill helpers with `positions` through a title parameter; keep `positions` tests unchanged and passing.
- [ ] 2.4 Compile the block inside `prepare_slice` under its own time cap; give a fault `unavailable`; carry `unavailable` with `slice_off` when the slice does not run; place the block after `positions` in the packet and at the terminal guard.
- [ ] 2.5 Keep every state of the block in the compact reply; add its `limits` wording; render it in the retrieve hook after `positions`.
- [ ] 2.6 Write the framing passage and the budget `standing_rules_max_chars`.

## 3. Tests

- [ ] 3.1 Through the MCP handler's default compact reply: a settling decision with its trail, a deadline-cut task discovery with the rule still served, an empty turn, an `unavailable` block, an injected fault, an unproven replacement walk, a turned-off slice, a unit with both traits, a compact unit with no authored date.
- [ ] 3.2 A restricted caller's `unchecked`, a predecessor beyond its page's text bound, a page hidden between compile and the terminal guard, a page bound tightened from none to a small value, a predecessor that no longer fits its page's bound, a restricted caller whose bound holds an item and its predecessor, a guard failure that keeps `about` and `supersession`, a fault and a `slice_off` block keeping their reasons at the terminal, and `annotate` raising `CurrencyUnavailable`.
- [ ] 3.3 Run the scoped modules for recall, positions, the compact reply and the hook.
- [ ] 3.6 Test that the framing passage tells the agent that rules may exist that are not shown when the block is `partial` or `unavailable`.
- [ ] 3.4 Run the real-model check on Sonnet and Haiku subagents with invented names: a settled turn, a revisited rule, a rule that does not settle the turn, two contradictory undated decisions; one draw while iterating, three draws per case at hand-over; record it in the eval-runs collection.
- [ ] 3.5 Read, read-only on the installed service, which `supersession` state the owner's own connector gets, and record it; if `unchecked`, open the follow-up change and tell the person.

## 4. Delivery

- [ ] 4.1 Run the full corpus, independent review, CI, merge and the ordinary release.
- [ ] 4.2 Measure activation latency before and after on the recall latency instrument; fail if the block's stage-time p50 exceeds `positions`' in either turn class, or if fewer task leads are served at the 6 s hook door.
- [ ] 4.3 After release, repeat the incident's turn shape on the installed service, read-only, and record the block's state, reason and items as served (for example `ready` with the rule, `unavailable`/`budget`, `empty` or `partial`/`truncated`), which shows which part to fix if the rule is missing.
- [ ] 4.4 Synchronize and archive after the non-optional tasks have code, test and merge evidence.
