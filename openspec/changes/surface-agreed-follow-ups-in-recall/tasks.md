# Tasks

Task 0 is: rebase after the `serve-the-whole-agenda-to-scripts` archive and re-run validation. The deltas of this
change modify requirements that change adds, so they validate in full only after its archive.

Each task names the proof that shows it done. Task 1's test is the change's acceptance proof; tasks 2 to 10 build
what it exercises.

## 0. Rebase after the prerequisite archive

- [ ] 0.1 Confirm that `main` holds the archive of `serve-the-whole-agenda-to-scripts`, whose tasks 7.2 to 7.4
  are open today. Rebase this branch on `main`. Run `openspec validate surface-agreed-follow-ups-in-recall
  --strict`, then the strict gate. Proof: both pass, and every `MODIFIED` header matches a requirement in
  `openspec/specs`.
- [ ] 0.2 Re-read each `MODIFIED` requirement in `openspec/specs` and refresh any text that the archive or later
  work changed. Keep requirements that later work added. Proof: the validate step of 0.1 passes after the refresh.

## 1. Acceptance

- [ ] 1.1 Add one scenario to `tests/test_agenda.py` through the existing `recall()` helper, against the real
  index. Seed these rows:
  1. A plan that declares `follow_up` with `owner`, `deferred_until`, `deferral_note` and `vault_owner: [me]`.
  2. An agreed item owned by `me`, an item owned by the programme, an item that is only considered, and a waiting item.
  3. An item dated today, an item deferred to tomorrow, and an item whose deferral passed with the person's words.
  4. A second plan with agreed items and no `vault_owner`.

  Expect the part's count, the three oldest rows in order, the exact `more`, `put_off`, the passed deferral's
  words and `owner_not_declared` for the second plan. Expect the census count of the part to equal recall's.
  Proof: the test passes, and it fails on `main`.

## 2. Schema 25 and the upgrade

- [ ] 2.1 Add `FOLLOW_UP_INDEX_SCHEMA_VERSION = 25`, point `SCHEMA_VERSION` at it, add the four columns and the
  partial index `item_dates_by_follow_owner`, and add a revision file that mirrors `versions/date_index.py`.
  Proof: a fresh store and an upgraded store report the same columns and indexes.
- [ ] 2.2 Reset every plan's `item_date_state` to warming with the cause `upgrade` in the same revision. Leave
  Records state alone. Proof: an upgrade test, patterned on `test_date_index.py`, finds two plans warming, one
  Records collection ready, no row lost and a clean integrity check.
- [ ] 2.3 Add the schema 25 paragraph to `docs/deployment.md`: what it adds, that it rewrites no row, and that
  rollback needs a restore. Proof: the paragraph matches the schema 24 paragraph's form.

## 3. Index entries

- [ ] 3.1 Carry the owner and deferral field names on a plan's effective declaration. Write the four values in
  `_entry` and `maintain_many`, with the deferral through `_instant`. Proof: a write test sets, moves and clears
  an owner and a deferral and finds the entry follow each change in the same transaction.
- [ ] 3.2 Extend `_unchanged` for the two field names, with the rule the date roles use. Proof: a revise that
  adds an owner field and `follow_up` stays ready, a revise that points `follow_up` at a populated field warms,
  and a revise of `vault_owner` does not warm.
- [ ] 3.3 Make the backfill build the four columns from stored rows. Proof: after the upgrade, the backfill fills
  them in batches and the plan turns ready.

## 4. The manifest key

- [ ] 4.1 Parse `follow_up.vault_owner` in `parse_follow_up` with the shape of `closed_states`: at most 32 distinct
  non-empty strings, each a choice of an enum owner field, and requiring `owner`. Pass the collection's profile
  to the parser. Proof: unit cases accept the valid list and refuse each rule with a message that names the fix.
- [ ] 4.2 Refuse `vault_owner` on a Records manifest at create and at revise, and say to keep the follow-up in a
  plan item. Proof: the refusal test leaves the stored manifest unchanged.
- [ ] 4.3 Add the key to `_follow_up_json_schema` and to the manifest hint. Proof: the published schema accepts
  the valid manifest of 4.1.

## 5. The registry

- [ ] 5.1 Add `PlanningValues.commitment_values(agreed=None)` beside `status_values`. It returns registered values,
  deprecated ones too, and raises `Unavailable` under the same conditions. Proof: tests cover the shipped values,
  a vault value with `agreed: true` and an unreadable overlay.

## 6. The agenda part

- [ ] 6.1 Add `agreed_undated` as part 6 and move `open` to part 7. Update every literal part number in
  `agenda.py`, `Reading.counts` and `agenda_census.py`. Proof: the existing agenda and census tests pass with the
  new numbers.
- [ ] 6.2 Add the `follow` classification and the new branch of `_PLAN_PART`, with `COALESCE` around both negations.
  Bind the agreed list, the known list and the pairs. Proof: the 1.1 scenario passes, and a probe finds the
  query plan `SEARCH item_dates USING INDEX item_dates_by_status`.
- [ ] 6.3 Add the recall rows statement on the partial index, ordered by `updated_txn` then row id, limit three.
  Proof: the query plan names `item_dates_by_follow_owner` and a test reads rows oldest change first.
- [ ] 6.4 Add `put_off`, `owner_not_declared`, `unknown_commitment` and `follow_ups_in_records`, and read the
  commitment values inside the existing `Unavailable` handler. Proof: one test per gap, and an unreadable registry
  names the plans as unchecked and counts nothing.

## 7. The block

- [ ] 7.1 Build the block: rows with `last_changed`, `more`, `put_off`, `read` and `move`, and the passed deferral's
  fields. Proof: tests read a one-plan block and a two-plan block.
- [ ] 7.2 Add the part to the counts line, the budget reserve and its cut order, and the `limits` text. Proof:
  a test with twelve dated rows and three follow-ups finds the cut order of the spec and an exact `more`.

## 8. The census

- [ ] 8.1 Add the part meaning to `_PART_MEANINGS` and `ROW_SCHEMA`. Proof: a census test serves an agreed item in
  `agreed_undated`, a deferred one in `open` with its `deferral`, and equal counts to recall.

## 9. The hook

- [ ] 9.1 Add the part to the hook's part list, tally and render lines, and the `move` line. Leave the plugin copies
  alone. Proof: the existing pin test passes, and a hook test finds the rows and the `move` line in the context.

## 10. Guidance and the user note

- [ ] 10.1 Edit the scaffold `planning-records.md`: how to declare `vault_owner`, how to record done, dropped and
  deferred, "never invent a deferral date", and that follow-ups belong in plan items. Proof: the scaffold leak
  test passes.
- [ ] 10.2 Add one file under `user-notes/`, written as `user-notes/README.md` says. Proof: the user-note check
  passes.

## 11. Real-model replay

- [ ] 11.1 Add plan seeding to the incidents harness. Today `seed_collections` creates Records only. Proof: a seeded
  case reads its plan item through the real tools.
- [ ] 11.2 Run the four cases and the pattern-breaking moves of the design on the real models, with a stdio client
  and with a hook client. State the cost first, as the Measurement spend rule says. Proof: the blind judge passes
  each case, and each case joins `admissions.jsonl`.

## 12. Delivery

- [ ] 12.1 Run the review: a full blind review, because the change migrates stored data and touches the hook.
  The reviewer decides whether the risk lens applies, because rollback needs a restore. Proof: the verdict names
  scale and C4 on the PR.
- [ ] 12.2 Merge and release in the ordinary way. Tell the owner of the census script that rows moved from `open`
  to `agreed_undated`. Proof: the release notes name the move.
- [ ] 12.3 Archive this change with `openspec archive`, and run the strict gate before and after. Proof: the gate
  passes both times and `openspec/specs` holds the new requirements.
- [ ] 12.4 After release, add `vault_owner` to each plan that holds the owner's follow-ups, with `plans.revise`.
  This is vault data, not repository work. Proof: the next recall counts the owner's agreed items.
