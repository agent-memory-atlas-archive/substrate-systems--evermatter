# Proposal

## Why

The owner agrees to work in a conversation, and the agent saves it as a plan item, for example "Send the signed
lease". The item has a commitment that is agreed and an owner, but often no date. No surface then brings it back.

- The recall agenda counts only items that hold a date or wait on someone. An open item with no date reaches
  `agenda.read` with the census flag off, so its part is NULL and recall counts it nowhere.
- An item whose start is in the past and that has no end and no due date also leaves the agenda for good after
  its start day.
- Only the census, which a script reads through REST, serves such items in its part `open`. The census does not
  tell an agreed item for the owner from other work, and no agent reads it.
- A plan item has an owner value, but nothing says which value means the owner of the vault. A word list in code
  would fix a value that each vault defines.

So the owner must remember to ask for these items. A conversation that never asks never hears of them.

## What Changes

- **A new agenda part, `agreed_undated`.** It comes after `ended_open`. Recall and the census share it, and the
  census part `open` comes after it. A plan item qualifies when it meets five rules. Its status is open and does not
  await someone. It holds no date from today on. Its commitment value is agreed in the Planning registry. Its
  plan lists its owner value. No deferral is in force. No code names an owner value.
- **A manifest key, `follow_up.vault_owner`.** A plan lists the owner values that mean the owner of the vault.
  A Records manifest that declares it is refused, and the message says to keep the follow-up in a plan item.
- **Recall serves the part.** The reply carries the exact count and up to three rows with ids, the item
  untouched longest first. It also carries the exact remainder with a ready `query_plan_items` call, the count put
  off by a deferral, and one `move` line for the agent. The counts line, the hook and `limits` say the same.
- **Visible gaps.** `owner_not_declared`, `unknown_commitment` and `follow_ups_in_records` name what the part
  could not check. Agreed follow-ups kept as Records rows stay named as not checked. No migration moves them.
- **Derived-index schema 25.** `item_dates` gains four columns (commitment, follow owner, deferral date,
  deferral kind) and one partial index. Every plan's index state resets to warming on upgrade.
- **Agent guidance, with no server cadence.** The agent raises the items once per conversation. "Not now" with no
  date stops the reminders for that conversation, writes nothing and invents no date. A dated "later" becomes a
  deferral write that keeps the person's words.

## Capabilities

### Modified Capabilities

- `context-activation`: the agenda gains the part, its row rules, its gaps, its budget order, the counts line, the
  limits text and the hook. It also gains the agent guidance for the part.
- `agenda-census`: the part order and the counts that recall and the census share.
- `structured-collections`: `follow_up.vault_owner`, the date index columns and the schema 25 warming.
- `planning`: recall reads `agreed` from the registry.

## Impact

- **Script consumers of the census.** A row that an agreed owner follow-up with no date held in part `open` moves
  to `agreed_undated`. A script that filters on `open` alone misses those rows. Tell the script's owner before
  release.
- **Upgrade window.** After the upgrade every plan reads as warming, named in the agenda and never counted as zero,
  until its backfill finishes in batches of 128 rows. Records collections stay ready.
- **Rollback needs a restore.** An earlier release refuses a schema 25 store. Back up the store with the release in
  use, as `docs/deployment.md` says for each schema step.
- **Vault data.** Each vault adds `vault_owner` to the plans that hold the owner's follow-ups with `plans.revise`.
  Until it does, recall shows zero and names `owner_not_declared`. That step is vault data, not repository work.
- **Files.** `src/evermatter/agenda.py`, `agenda_census.py`, `recall_summary.py`, `planning_values.py`,
  `structured_collections.py`, `collection_store/date_index.py`, `collection_store/schema.py`, a new migration
  revision, the hook copy of the part list, the scaffold planning guidance, `docs/deployment.md` and one user note.
  The plugin copies of the hook stay as they are: the release regenerates them.

## Non-Goals

- No reminder, notification or schedule in Evermatter, and no persisted record of what recall showed.
- No migration of Records rows that hold follow-ups, and no change to dated parts.
- No change to what the census serves for any other part, and no change to its row cap.
- No owner value, status or commitment value in code.

## Prerequisite

The change `serve-the-whole-agenda-to-scripts` adds the census, `follow_up` and the `agreed` attribute. Archive
it before this change lands. Task 0 rebases on that archive.
