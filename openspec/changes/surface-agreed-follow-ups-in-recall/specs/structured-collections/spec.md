## ADDED Requirements

### Requirement: A plan lists the owner values that mean the vault owner
A plan manifest MAY declare `follow_up.vault_owner`: at most 32 distinct non-empty strings, each a value of the
`owner` field. It SHALL require `owner`. When the `owner` field declares choices, each listed value SHALL be one of
them. A Records manifest SHALL NOT declare it. Create and revise SHALL refuse a breach, save nothing and name the
fix. Code SHALL NOT name an owner value.

#### Scenario: A vault owner list
- **WHEN** a plan declares `follow_up: {owner: assignee, vault_owner: [me]}` and `assignee` is a string field
- **THEN** the manifest is accepted

#### Scenario: A list without an owner field
- **WHEN** a manifest declares `follow_up: {vault_owner: [me]}`
- **THEN** the manifest is refused with a message that asks for `owner`

#### Scenario: A value that the owner field does not offer
- **WHEN** the `assignee` field declares the choices `me` and `team` and `vault_owner` lists `them`
- **THEN** the manifest is refused with a message that names `them` and the choices

#### Scenario: A Records collection
- **WHEN** a Records manifest declares `follow_up: {owner: assignee, vault_owner: [me]}`
- **THEN** the manifest is refused with a message that names `vault_owner` and says to keep the follow-up in a plan item

#### Scenario: The list changes
- **WHEN** the owner revises a plan to add a value to `vault_owner`
- **THEN** the next recall counts the plan's matching items, and the plan does not warm

### Requirement: A Planning date index entry holds the follow-up values
An entry for a Planning row SHALL also hold the row's raw `commitment` value, the raw value of its `follow_up.owner`
field, and its `follow_up.deferred_until` value with its kind. It SHALL hold no deferral words. The write that
saves, changes or retracts the row SHALL update these values in the same transaction.

#### Scenario: An edit moves an agreed item
- **WHEN** the owner edits a plan item to set `deferred_until` to tomorrow
- **THEN** the same write updates the entry, and the next recall counts the item under `put_off`

### Requirement: The follow-up values warm the plans that need them
The upgrade that adds the follow-up values SHALL reset every plan's index to warming with the cause `upgrade`, and
SHALL leave Records collections ready. A `follow_up` declaration that names, as `owner` or `deferred_until`, a field
that rows already hold SHALL reset the plan to warming. A change of `vault_owner` SHALL NOT.

#### Scenario: The upgrade
- **WHEN** a store at the previous schema holds two plans and one dated Records collection and this release opens it
- **THEN** both plans read as warming with cause `upgrade`, the Records collection stays ready and no row is lost
- **AND** each plan's agreed follow-ups appear once its backfill finishes

#### Scenario: A follow-up declared on a populated field
- **WHEN** the owner revises a plan so that `follow_up.owner` names a field that rows already hold
- **THEN** the plan reads as warming with cause `declaration` until its backfill finishes

#### Scenario: A follow-up declared on a new field
- **WHEN** the owner revises a plan to add an optional `assignee` field and `follow_up: {owner: assignee}`
- **THEN** the plan stays ready and no stored row is rewritten

## MODIFIED Requirements

### Requirement: A follow-up declaration is read when rows are served
A reader SHALL read a collection's `follow_up` fields from each row when it serves the row. Only the date index
SHALL hold two of them, `owner` and `deferred_until`, to place a plan item in a part. A change of the declaration SHALL take effect on the next
read, or the plan SHALL read as warming. A manifest stored with an invalid `follow_up` SHALL stay readable, its rows
SHALL serve no owner values, and a reader that reports coverage SHALL name the declaration as invalid rather than
absent.

#### Scenario: A declaration is added
- **WHEN** the owner revises a plan to add an empty `assignee` field and declare `follow_up` for it, then reads
  the census straight after
- **THEN** the census serves the plan's owner values with no warming entry

#### Scenario: An older invalid declaration
- **WHEN** a stored manifest carries a `follow_up` that names a missing field
- **THEN** its collection still reads, its rows serve null owner values, the census names it as
  `invalid_follow_up`, and its next create or revise refuses
