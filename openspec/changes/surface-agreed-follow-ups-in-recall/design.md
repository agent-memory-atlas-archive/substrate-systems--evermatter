## Context

The agenda reading (`agenda.read`) is the one reading that recall and the census share. It places each open plan
item in the first part whose rule it meets (`_PLAN_PART`, first part wins). Recall binds `rest=0`, so an open item
that no dated part holds gets no part and counts nowhere. The census binds `rest=1` and serves those items in part
`open`.

An agreed item with no date therefore reaches only a script that reads the census. A plan item has an owner field
(`follow_up.owner`), a deferral field and a commitment. The date index holds none of them. No manifest key says which
owner value means the owner of the vault.

This design adds one part and the minimum index and manifest data to place a row in it. It adds no timer and no
state about what recall showed.

## Goals / Non-Goals

**Goals**

- An agreed item for the owner with no date reaches recall in every conversation, with no ask from the person.
- Recall and the census count the part alike, from one reading.
- Each value the part shows says what it is. An unknown stays visible and is never zero.
- The part costs a seek on an existing index plus one partial index. It adds no per-row decode to a recall.
- No code names an owner value, a commitment value or a status.

**Non-Goals**

- No reminder, notification or schedule in Evermatter, and no persisted record of what recall showed.
- No migration of Records rows that hold follow-ups.
- No change to the dated parts, the census row cap or the census row shape.

## Decisions

### 1. One shared part, `agreed_undated`, after `ended_open`

`PART_NAMES` gains `6: agreed_undated` and `open` becomes part 7. The part list, `Reading.counts`, the census part
meanings, the counts line, the hook tally and every literal part number in `agenda.py` follow from it. The census
takes `PARTS` from `PART_NAMES`, so it counts the new part with no second list.

Rejected:
- A sub-count inside `open`: it breaks the rule that a row sits in one part.
- A recall-only block outside the parts: recall and the census would stop agreeing on counts.

### 2. The qualifying rule is SQL over the index

One classification expression, `follow`, reads each row once. Both the count statement and the rows statement use
it. It runs only after the earlier parts have claimed their rows, so the dated parts and `waiting` keep first
claim. Its branches, in order:

1. The row holds a date from today on: no value. This is rule 2 of the spec.
2. The commitment is NULL: no value. A row with no commitment is not agreed.
3. The commitment is not in the registry's known values: `unknown`, when the row could be the owner's.
4. The commitment is not in the registry's agreed values: no value.
5. The owner value is empty, or its plan lists no `vault_owner`: `undeclared`.
6. The pair (collection, owner value) is not listed: no value.
7. The deferral is in force: `put_off`.
8. Otherwise: `listed`. Part 6 holds these rows.

"Holds a date from today on" means that `starts`, `finishes` or `due` is at or after today's bound. The agenda's
existing `_from` helper reads each as a date or as a datetime. The negation must sit inside `COALESCE(..., 0)`. The
helper returns NULL for a row with no date kind, and `NOT NULL` is NULL, so an undated row would otherwise vanish. A
synthetic SQLite probe showed this: without `COALESCE`, the undated row and the past-start row both returned NULL.

A deferral is in force when its local day is after today: `_from(deferred, deferred_kind, '1')`, also inside
`COALESCE`. The item returns on its own day.

A row whose `starts` is in the past, with no end and no due date, holds no date from today on. It qualifies. Today
such a row leaves the agenda for good after its start day.

Rejected:
- A literal owner value in code: it fixes in code what each vault defines (registry C4 and C6).
- Treating an empty owner value as the owner: it states an unknown as a fact.
- A threshold such as "untouched for N days": it adds a knob and hides a fresh agreement.

### 3. The owner of the vault is data: `follow_up.vault_owner`

`follow_up` gains `vault_owner`, a list of at most 32 distinct non-empty strings. It requires `owner`. When the
`owner` field is an enum, each value must be one of its choices. The check has the shape of `dated.closed_states`.
`parse_follow_up` takes the collection's profile, as `parse_subject` does. A Records manifest that declares
`vault_owner` is then refused, with a message that says to keep the follow-up in a plan item. The JSON schema and the
manifest hint name the key.

The agenda reads `vault_owner` from the manifest at each read and binds it as a flat list of
`[collection_id, value]` pairs. The index does not hold it, so a change of the list needs no rebuild.

Rejected:
- One vault-wide self value: it cannot be checked against each plan's enum choices.
- A `link` owner to a person page: `follow_up.owner` refuses links, and a page read would add a read per row.
- Decoding each row's payload at read time: the cost grows with the plan, not with the answer.

### 4. `agreed` comes from the registry

`PlanningValues` gains `commitment_values(agreed=None | True | False)`. It follows `status_values`: it returns
registered values, deprecated ones included, and it raises `Unavailable` under the same conditions. Recall binds
the agreed list and the known list. The shipped values set `agreed: true` on `committed` only, and a vault value may
set it. An unreadable registry becomes the gap that the agenda already names, "could not read plan statuses", and the
plan counts nothing. No code compares a commitment value with a literal.

Rejected: reading the `agreed` attribute from each row's payload. The registry owns the attribute, and the index
holds the row's commitment value.

### 5. Schema 25: four columns and one partial index

`item_dates` gains `commitment TEXT`, `follow_owner TEXT`, `deferred TEXT` and `deferred_kind TEXT` with the same
`CHECK` on the kind that the other kinds carry. A new partial index serves the rows statement:

```
item_dates_by_follow_owner ON item_dates(collection_id, follow_owner)
  WHERE family='planning' AND follow_owner IS NOT NULL
```

- A new constant `FOLLOW_UP_INDEX_SCHEMA_VERSION = 25` and a revision file in `migrations/versions/` mirror schema
  24. `SCHEMA_VERSION` points at the new constant.
- The pair `CHECK` of the existing date columns cannot be added with `ALTER TABLE`. The writer sets
  `deferred` and `deferred_kind` together, and a store test asserts it.
- The upgrade resets the index state of every plan to warming with the cause `upgrade`. It finds plans from the
  stored manifest frontmatter, as `_needs_index` does. Records collections keep their state, because their rows
  gain no column value.
- `date_index.effective` carries the names of the owner and deferral fields for a plan. `_entry` writes the four
  values, and `maintain_many` writes them in the same transaction as the row. The backfill reuses `_entry`.
- `_unchanged` compares the two field names with the rule it uses for date roles. A role that moves from nothing to
  a field that the old schema lacked changes no entry. A revise that adds an owner field and `follow_up` therefore
  stays ready. A role that names a field that rows already hold warms the plan, with the cause `declaration`. A change of
  `vault_owner` never warms.
- The deferral value passes through `_instant`, as the date roles do. A value that cannot be read stores nothing,
  so the item surfaces. Only an import can write such a value.

Rejected:
- A separate table: the rows statement would join it for each candidate row.
- Indexing `vault_owner` as a column: a list change would then need a rebuild.

### 6. Recall serves up to three rows, oldest change first

Recall reads the part's rows with a statement of its own, as it does for parts 1 to 5. It keeps them in their own
list, away from the 12-row dated cap and its sort. The statement cross-joins `json_each(:pairs)` to `item_dates` on
the partial index and keeps rows of part 6. It orders by the row's `updated_txn` in `items`, a primary-key lookup per
candidate, then by `row_id`, and takes three. Any write to a row moves it to the back,
so the order rotates by itself.

The census keeps its own in-part order (date, then row id) and its cut by collection id. Only the part rule is
shared, so the counts agree.

`last_changed` is the owner's local date of the commit time of the row's last write. `_title` already reads it
for the titled rows. It is null when no time is known, and the field says "last change", not "created".

Titles come from one `_title` call per collection that holds a served row, at most three rows.

Rejected:
- Rotating by a stored "last shown" value: a write on every read.
- A cadence held in server memory: it is per process, it resets on restart, and it has no key on stateless HTTP.

### 7. The put-off count and the gaps ride the count statement

The count statement already groups by part and collection. It gains `follow` as a group column, like the
`closed` flag of the Records count. Recall keeps rows whose part is NULL when `follow` is `unknown`, `undeclared`
or `put_off`. The census keeps them in part `open` as before.

- `put_off`: rows with `follow = put_off`. They are counted, never listed, and the census serves them in part
  `open` with their `deferral`.
- `owner_not_declared`: rows with `follow = undeclared`, as "<plan> (n)". An empty owner value in a plan that does
  declare `vault_owner` joins it. A plan with no such row adds nothing.
- `unknown_commitment`: rows with `follow = unknown`. A row "could be the owner's" when its owner value is listed
  or empty, or when its plan lists none. This keeps legacy values on programme-owned rows out of the line.
- `follow_ups_in_records`: a Records collection that the reading visits and that declares `follow_up`, with the
  route `query_records`. A Records collection that declares `follow_up` and no `dated` is not in
  `item_date_state`, so the reading never visits it and cannot name it without a manifest scan. This limit is
  stated, not hidden: see Risks.
- A NULL commitment is "not agreed", not "unknown", so it adds no gap.

### 8. What recall shows and what the agent is told

Block shape:

```
"counts": {..., "agreed_undated": 5},
"agreed_undated": {"rows": [{"title": "Send the signed lease", "in": "Household", "state": "active",
                             "last_changed": "2026-10-02", "id": "k3m9x2ab.q7r4"}],
                   "more": 2, "put_off": 1, "read": {...}, "move": "..."}
```

- A row adds `deferred_until` and `deferral_note` only when its deferral has passed and the plan declares both and
  the row holds them.
- `read` is a ready `query_plan_items` call for one plan. Its filters use `in` on three columns: the owner field
  over the listed values, the commitment over the agreed values, and the status over the open, not-awaited
  statuses. The call may also return dated or put-off items, and `read` says so. For several plans, `read` lists
  each plan's title with its count.
- `move`: "Raise these once in this conversation. Record what the person decides: done, dropped, or put off to a
  date they give." It shows only while a row shows.
- The counts line adds "N agreed follow-ups for you with no date". `limits` says that the agenda shows up to three
  of a plan's agreed follow-ups with no date besides its dated and waiting items.
- The hook keeps its own part list. It gains the new part, the tally and the render lines, cut by whole line as
  today. A test already pins the hook list to the agenda's. The plugin copies of the hook stay as they are, because
  the release regenerates them.
- The planning guidance in the scaffold gains how to declare `vault_owner`, how to record done, dropped and
  deferred, and "never invent a deferral date".

### 9. Budget and cut order

The part's three rows come on top of the 12 dated rows. Recall reserves a quarter of `limit_chars` for the whole
agenda, as before: 1,500 characters at the default 6,000. A synthetic block with three rows, a remainder, a
put-off count, a `read` call for one plan and a `move` line serialises to about 750 characters. That is half the
reserve, so the dated rows keep the rest.

When the room is short, recall cuts in this order: the third and second rows of the part, then `read`, then dated
rows from the end, then the first row of the part. The counts, `more` and `put_off` ride past the cap, and `more` always
equals the count minus the rows served. `move` shows only while a row shows. This keeps one agreed item visible
longer than a dated row, because no other agent-facing surface brings these items up unasked.

### 10. No cadence state: the agent raises items once

Recall keeps no state. The scaffold guidance and the `move` line tell the agent to raise the served items once per
conversation. A conversation that never recalls gets no reminder through the connector. The server instructions ask
for `recall_context` once per new subject, and this change does not widen them. A hook client gets the rows at
session start and on every turn.

- "Not now" with no date stops the reminders for the conversation, writes nothing and invents no date. The agent
  may ask for a date.
- A dated "later" is a deferral write. The person's words go in `deferral_note`.
- "Stop reminding me" gets one question: done, dropped, or put off to a date.

Rejected:
- Cadence in server memory: per process, lost on restart.
- Cadence on a stored last-shown value: a write on every read.
- A default put-off period for "not now": it invents a date that nobody gave.

### 11. Records follow-ups stay named, not moved

Agreed follow-ups kept as Records rows stay under `follow_ups_in_records` as not checked. No migration moves
them to plan items, and the part never counts a Records row.

## Cost

Both statements use indexes that exist, plus one.

- The count statement keeps its plan `SEARCH item_dates USING INDEX item_dates_by_status (family=? AND
  collection_id=? AND status=?)`. It evaluates the classification once per open row, with three bound lists. It
  stays one pass over the open rows of the reached plans. A synthetic in-memory probe of 90,000 rows, run against
  the real schema 24 table plus the four columns, kept this plan.
- The rows statement runs `SCAN o VIRTUAL TABLE`, then `SEARCH d USING INDEX item_dates_by_follow_owner
  (collection_id=? AND follow_owner=?)`, then a primary-key lookup of `updated_txn` for each match, then a sort and
  `LIMIT 3`. The lookup count is the owner's matching rows, never the plan's rows. The same probe showed this plan.
- A correlated per-collection lookup, as `_SHUT` does for closed states, repeats work for each collection. The
  rows statement therefore binds one flat list of pairs.
- Each write adds four values to `maintain_many` and one partial-index entry for a row that has an owner value.
- Titles cost one `_title` call per collection that holds a served row, for at most three rows.
- Old debt, not changed here: every recall visits every open plan row three times (count, rows, status walk).

## Honest values

- Each count is exact. A count of zero with an unchecked entry beside it reads "none found in what was checked",
  as the counts line already does for the dated parts.
- A warming, busy or unavailable plan is named, never counted as zero. After the upgrade every plan warms.
- `last_changed` says "last change" and is the owner-local date of the last write. It is null with no time.
- A deferral shows its date and the person's words only after it has passed, when the plan declares the fields and
  the row holds them. While it is in force, the row is counted in `put_off` and not listed.
- The three gaps name what the part could not decide. None of them is silent.

## Proof plan

The workflow is "an agreed follow-up with no date reaches the owner without being asked".

1. **Recall door, one scenario in `tests/test_agenda.py` through `recall()`.** A plan declares `follow_up` with
   `owner`, `deferred_until`, `deferral_note` and `vault_owner: [me]`. The plan holds these items: an agreed
   item owned by `me`, an item owned by the programme, an item that is only considered, a waiting item and an item
   dated today. It also holds an item deferred to tomorrow and an item whose deferral passed with the person's words. A second plan holds agreed items and no
   `vault_owner`. The test asserts the count, the order, `put_off`, the words, `owner_not_declared`, and that the
   census count of the part equals recall's. It runs against the real index, with no mock of the store.
2. **Migration check.** A schema 24 store upgrades. Plans read as warming and never as zero, the backfill fills the
   columns, and the part serves. A revise that adds a new owner field and `follow_up` stays ready. A revise that
   points `follow_up` at a populated field warms. A revise of `vault_owner` does not warm. The existing upgrade test
   in `tests/test_date_index.py` is the pattern.
3. **Real-model replay in the incidents harness** (`benchmarks/membench/outcome/incidents`), multi-turn, with the
   blind judge. The seeding gains a plan, because `seed_collections` creates Records only.
   - Case 1, stdio client with no hook: the first turn is unrelated, the agent raises the owner's item once, and
     never raises the others.
   - Case 2, "not now": the agent mentions nothing further, writes nothing and invents no date. A variant, "not
     until after New Year", sets `deferred_until` and keeps the words.
   - Case 3, "stop reminding me": the agent asks done, dropped or put off to a date.
   - Case 4: an injected agenda failure makes the agent say that it could not check.
   - The moves of the `pattern-breaking` skill run beside each case, in the words that a real user would use. They are a vague
     reply ("whatever works") to the question for a date, two choices in one answer, a back-reference ("the
     second one") after the list, and a topic switch that comes back. The seeded vault is a test store with no external
     effect, so no move can confirm a live action.
   - The cases run again with a hook client. Each case joins `admissions.jsonl` as the harness README says.
   - Spend follows the eval-loop skill and the Measurement spend rule: state the cost first, run the cheapest
     check that answers the question, then the full run.

The scale lens: the part's cost is a seek and a bounded sort. The cost note above states the two plans. A review
names scale and C4 (vocabulary fixed in code): the change adds no vocabulary list.

## Risks / Trade-offs

- **Upgrade window.** Every plan reads as warming until its backfill finishes, so the part shows nothing for
  that time. The agenda names each plan as warming. Batches of 128 rows bound the work in each pass.
- **Rollback needs a restore.** An earlier release refuses a schema 25 store. `docs/deployment.md` gains the
  paragraph that every earlier schema has.
- **No `vault_owner`, no reminder.** Until a vault declares the list, recall shows zero and names
  `owner_not_declared`. This is deliberate: the alternative fixes an owner value in code.
- **Census consumers.** A script that filters on `open` misses the rows that moved to `agreed_undated`.
- **Raised too often or too rarely.** The agent's once-per-conversation rule is text, not state. If replays show
  repeats, the lever is an in-process session cadence. This change does not build it.
- **Records follow-ups with no `dated`.** `follow_ups_in_records` cannot name a Records collection that the
  reading never visits. The guidance says that follow-ups belong in plan items.
- **A conversation that never recalls.** It gets no reminder through the connector. A hook client does.

## Debt (reported, not changed here)

- `planning.py` names the literal commitment value `committed` in `_committed` and the lifecycle validation. The
  scaffold already says a vault commitment value may carry `agreed`. This change does not touch those checks.
- Every recall visits every open plan row three times.
- `undated()` names only plans with no date roles, so recall names no undated item of a plan that declares dates.
