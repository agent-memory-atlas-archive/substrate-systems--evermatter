## ADDED Requirements

### Requirement: The part agreed_undated holds the owner's agreed items with no date
The part `agreed_undated` SHALL hold each Planning item that no earlier part holds and that meets all these rules:
1. Its status class is `open`, and its status does not declare `awaits`.
2. It holds no start, end or due date from today on.
3. Its `commitment` value has `agreed: true` in the Planning values registry.
4. Its plan lists the value of its `follow_up.owner` field in `follow_up.vault_owner`.
5. Its `follow_up.deferred_until` value is empty, or its local day is today or earlier.

#### Scenario: An agreed item with no date
- **WHEN** a plan item is open, has a commitment value with `agreed: true`, has an owner value that its plan lists
  in `vault_owner`, and holds no date
- **THEN** the agenda counts it under `agreed_undated`

#### Scenario: Items that do not qualify
- **WHEN** a plan holds an agreed item owned by a value that `vault_owner` does not list, an item whose commitment
  has `agreed: false`, and an item in a status that declares `awaits`
- **THEN** none of them is in `agreed_undated`, and the awaited item is under `waiting`

#### Scenario: A dated agreed item stays in its dated part
- **WHEN** an agreed item for the owner is due in three days
- **THEN** it is under `next_days` and not under `agreed_undated`

#### Scenario: An old start with no end
- **WHEN** an agreed item for the owner has a start date last week and no end and no due date
- **THEN** it is under `agreed_undated`

### Requirement: The part serves three rows, the oldest change first
The agenda `counts` SHALL hold the part's exact count. The part SHALL serve up to three rows, ordered by the date
of the row's last write, oldest first, then by row id. Each row SHALL carry its title, its plan's title, its status,
`last_changed` and its id. `last_changed` SHALL be the owner's local date of the last write, and null when no time
is known.

#### Scenario: Five items qualify
- **WHEN** five items qualify and their last writes are on five different days
- **THEN** the part counts five and serves the three whose last write is oldest, in that order

#### Scenario: An edit moves an item back
- **WHEN** the owner edits the item that was served first
- **THEN** it is served after the items that were untouched longer

### Requirement: A deferral hides an item until its day
An item whose deferral is in force SHALL NOT be a row of the part. `put_off` SHALL count the items that meet rules
1 to 4 of the part, that no earlier part holds, and whose deferral is in force. A row whose deferral has passed
SHALL carry `deferred_until` and `deferral_note` when its plan declares them and the row holds them.

#### Scenario: A deferral in force
- **WHEN** an agreed item for the owner has `deferred_until` set to tomorrow
- **THEN** it is not a row, `put_off` counts it, and on that day it is a row again

#### Scenario: A passed deferral keeps the person's words
- **WHEN** an agreed item has `deferred_until` set to last week and `deferral_note` holding the person's words
- **THEN** the row carries both values

### Requirement: The part states its remainder and its next move
The part SHALL carry `more`, the exact count of its items that it did not serve. When `more` is above zero, it SHALL
carry `read`: for one plan, a ready `query_plan_items` call, and for several plans, each plan's title with its
count. While a row shows, it SHALL carry `move`, one line that tells the agent to raise the items once in the
conversation and to record what the person decides.

#### Scenario: More items than rows
- **WHEN** five items qualify in one plan
- **THEN** the part reports `more: 2` and a ready `query_plan_items` call for that plan

#### Scenario: Items in two plans
- **WHEN** unserved items sit in two plans
- **THEN** `read` names each plan with its count

### Requirement: The agent raises agreed follow-ups once and invents no date
Recall SHALL keep no record of what it served. The `move` line and the planning guidance SHALL tell the agent to
raise the served items once per conversation, whatever the first topic is. "Not now" with no date SHALL stop the
reminders for that conversation, write nothing and invent no date. A dated "later" SHALL become a deferral write
that keeps the person's words in `deferral_note`.

#### Scenario: An unrelated first turn
- **WHEN** the first message of a conversation is about another subject and recall serves two agreed follow-ups
- **THEN** the agent answers the message, raises each served item once, and never again in that conversation

#### Scenario: Not now without a date
- **WHEN** the person answers "not now" and gives no date
- **THEN** the agent stops the reminders for that conversation, writes no change and invents no date

#### Scenario: Later with a date
- **WHEN** the person says an item can wait until after a named date
- **THEN** the agent writes `deferred_until` for that date and keeps the person's words in `deferral_note`

#### Scenario: Stop reminding me
- **WHEN** the person asks the agent to stop the reminders for an item and gives no reason
- **THEN** the agent asks whether the item is done, dropped, or put off to a date

### Requirement: The part names a plan that does not say who the owner is
A plan with an open item that has an agreed commitment and no date SHALL be named `owner_not_declared`, with the
plan's title and the count of such items, when the plan declares no `follow_up` or no `vault_owner`, or when the
item's owner value is empty. Such items SHALL NOT be counted in `agreed_undated`. A plan with no such item SHALL add
no entry.

#### Scenario: A plan with no vault owner list
- **WHEN** a plan holds three agreed, open, undated items and declares no `vault_owner`
- **THEN** `agreed_undated` counts none of them, and `owner_not_declared` names the plan with the count three

### Requirement: The part names commitment values that the registry does not know
The agenda SHALL name `unknown_commitment` with a count: open items with no date whose commitment value the
registry does not hold and that could be the owner's. An item could be the owner's when its owner value is listed or
empty, or when its plan lists no owner value. An item with no commitment value is not agreed and SHALL NOT be named.

#### Scenario: A value the registry does not hold
- **WHEN** an open item for the owner has a commitment value that no registry entry names
- **THEN** it is not in `agreed_undated`, and `unknown_commitment` counts it

#### Scenario: An item with no commitment
- **WHEN** an open item has no commitment value
- **THEN** it is not in `agreed_undated`, and the agenda names nothing for it

### Requirement: Follow-ups kept in Records are named as not checked
The agenda SHALL name `follow_ups_in_records` for each Records collection that it reads and that declares
`follow_up`, with `query_records` as the route to read it. A Records row SHALL NOT join `agreed_undated`.

#### Scenario: A Records collection declares a follow-up
- **WHEN** a dated Records collection declares `follow_up`
- **THEN** the agenda names it under `follow_ups_in_records`, and none of its rows is in `agreed_undated`

### Requirement: The part has its own room and its own cut order
Recall SHALL keep up to three rows of `agreed_undated` beyond the 12 dated rows. When the reserve is short, it SHALL
cut in this order: the third and second rows, then `read`, then dated rows from the end, then the first row. The
counts, `more` and `put_off` MAY exceed the cap, and `more` SHALL equal the count minus the rows served.

#### Scenario: A tight reserve with many dated rows
- **WHEN** twelve dated rows and three agreed follow-ups do not fit the reserve
- **THEN** the third and second follow-ups go first, then `read`, then dated rows from the end
- **AND** `more` still equals the count minus the rows served

### Requirement: The counts line names agreed follow-ups
When the count of `agreed_undated` is above zero, the one line of the agenda's counts in `user_summary` SHALL say how
many agreed follow-ups for the owner have no date. A count of zero with an unchecked entry beside it SHALL read as
none found in what was checked.

#### Scenario: Three follow-ups
- **WHEN** the part counts three
- **THEN** the counts line says three agreed follow-ups for the owner have no date

#### Scenario: A plan that is warming
- **WHEN** the date index of a plan is warming after an upgrade
- **THEN** the agenda names the plan as warming and never counts its agreed follow-ups as zero

## MODIFIED Requirements

### Requirement: Recall carries the owner's dated agenda
Every recall that is not withheld SHALL carry an `agenda` block for the owner, whatever the turn resolves, except
as "The agenda states what it could not check" says for a vault that keeps its collections in files. Its
parts SHALL be `today`, `waiting` (status declares `awaits`, any date), `overdue` (past `due`, or past the end
of a window with no start), `next_days` (next seven days), `ended_open` and `agreed_undated`. A row SHALL appear
in the first part, in that order, whose rule it meets.

#### Scenario: An untopical question gets the agenda
- **WHEN** the owner asks "What do I have on today?" and recent activity is all engineering work
- **THEN** the reply carries the agenda with that day's windows, awaited items, overdue items and the next seven
  days, each with its state and id

#### Scenario: An approval awaited beyond the horizon
- **WHEN** an open item in an `awaits` status is dated ten days ahead
- **THEN** it appears under `waiting`

#### Scenario: An item retracted from its plan
- **WHEN** a dated item or row is retracted
- **THEN** the next agenda does not list it

#### Scenario: An agreed item with no date
- **WHEN** an open item for the owner has an agreed commitment and no date
- **THEN** the agenda carries it under `agreed_undated`, after every dated part

### Requirement: The limits agree with the agenda
The `limits` of a recall SHALL NOT say that Planning items were not read for a collection that the agenda read.
Because the agenda shows only a plan's dated and waiting items and up to three agreed follow-ups with no date,
`limits` SHALL say so for that plan and keep the route to its other items.

#### Scenario: A plan the agenda read
- **WHEN** the agenda read a plan collection and the packet body did not
- **THEN** `limits` says the agenda shows only that plan's dated and waiting items and up to three agreed
  follow-ups with no date, and names the tool for the rest

#### Scenario: The agenda compresses its plan names
- **WHEN** the agenda cannot name which reached plans it checked
- **THEN** `limits` says their coverage is unclear and gives the route to read them

### Requirement: Hook sessions carry the agenda
A client whose hook gives it recall context, and that skips `recall_context`, SHALL still receive the agenda's
counts line and its rows, within the hook's own size ceiling. The hook SHALL carry the rows of `agreed_undated` and
their `move` line. Its part list SHALL name every part that recall names.

#### Scenario: A hook session asks what is on today
- **WHEN** a hook-driven session receives its session context
- **THEN** the context carries the agenda's counts and rows

#### Scenario: A hook session with agreed follow-ups
- **WHEN** a hook-driven session starts and the owner has agreed follow-ups with no date
- **THEN** the context carries their count, their rows and the `move` line
