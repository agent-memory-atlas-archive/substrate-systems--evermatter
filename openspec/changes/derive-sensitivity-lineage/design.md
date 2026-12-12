# Design

## Context

A page or Records row holds its own sensitivity classes in its `sensitivity` field, in registry token form. Governance cannot read them: no scope selects by class, and a note written from a labelled page holds no label. The governance kernel decides every restricted read through `_scope_matches`, and a stored scope set answers for a page while its currency proof holds. This change adds stored lineage and lets the kernel read it as a subject input.

Terms:

- **Item**: a stored page, a Records row, a row's history companion, or a binary.
- **Claim**: a citation through a relation that carries the closed behaviour `inherits_sensitivity`, as the citing item states it.
- **Effective classes**: an item's own classes plus the effective classes of every item its claims name.
- **Class scope**: a scope with a `sensitivity` selector. **Class policy**: a policy with at least one.
- **Unproven**: an item whose effective classes the store cannot prove at the request's snapshot.
- **Lineage unsettled**: the store cannot prove lineage for the vault.

## Goals / Non-Goals

Under a class policy, filtering reads exclude withheld items and their inheriting citers. The governance kernel's existing exceptions still apply, including approved bridge abstractions. The owner can inspect unknowns.

Non-goals: per-version history classes, a mask or owner unlink, an owner operation that drops a retired name, `sources` as a Records tool argument, and case-blind path selectors. Each is deferred.

## Decisions

### D1. The store keeps lineage; the kernel reads it

One owner object, owner version 14, holds the derived tables. Only the store thread writes them.

- `sensitivity_items(item_id, key, content, generation)` holds one row per item. `key` is the page path or the row or history key. `content` pins the derivation to the page hash or the row and collection manifest versions. `generation` rises when the effective classes change.
- `sensitivity_support(item_id, class, basis)`: one row per class an item holds. `basis` is the closed set `own`, `cited`. A reserved unknown marker that no registry token can equal stands for "unknown".
- `sensitivity_names(lookup_key, item_id, prior)`: the lookup keys an item answers to. `prior` marks a key kept from a path the item had before a move.
- `sensitivity_claims(stater, lookup_key, reverse)`: the claims an item states. `reverse` puts the claim on the other item.
- `sensitivity_edges(citer, target, stater, lookup_key)`: resolved claims. An edge records the claim that made it, so a stater's re-derivation and a lost name each remove only their own edges.
- `sensitivity_work(kind, item_id, class)`: pending rechecks.

Two tables sit outside the owner object. `sensitivity_retired(lookup_key, class, reverse)` is durable store data: no pass rebuilds it, and a store-mode rollback keeps it and exports it with the audit trail. It holds the classes that a removed item held, in two kinds of row. A retired name (`reverse` 0) keeps them under each name that the item answered to. A retired claim (`reverse` 1) keeps them under each name that the item's reverse claims named. `sensitivity_owed(key, cited)` holds debt rows that database triggers on `page_admission` and `item_rows` write, so any build that changes an item leaves the debt, including a build without lineage.

`store_meta` holds a pages stamp, one rows stamp per collection, the claim-rules digest and a readiness mark.

Lineage holds every registered class, whatever the policy, so a simulate under a prospective policy is exact and a new class scope needs no build. The store keeps lineage in every store vault, with or without a class scope. A lineage that the store built only when a class scope first appears could not recover the retired names of labelled pages deleted before then, so that scope would release their citers.

Alternatives: a read-time class view composed at every deciding route (rejected: about 30 composition sites and frontmatter citations that graph edges do not resolve); labels copied into page bytes at write time (rejected: a label added later cannot reach existing citers).

### D2. Claims resolve by name and take every match

One function reads an item's claims from declared relations. A claim matches the graph's path, stem and title keys, identities, canonical references, prior paths, and retired names. The store drops an edge to the citing item itself. Other items that match the same name still contribute their classes.

A reverse claim makes every item that answers to its name a citer of the item that states it. That claim outlives its stater as a retired claim. An item that answers to the claimed name keeps the removed item's classes, and a later item that takes the name inherits them, as a claim on a retired name does.

### D3. Growth is synchronous; a removal is proven lazily

The page step updates lineage in the derivation transaction after the graph rows. Each new class reaches every transitive citer in one recursive statement. Removing an own label keeps its class as provisional cited support and queues a recheck. The store thread rechecks reachability from an own holder, a retired name that the item claims, or a retired claim on a name that the item answers to, and removes unsupported classes. Every committed snapshot keeps each target's classes on all its citers.

A removal never releases an item that held a class through a claim that the removed item stated. Before the store drops the removed item's edges, it writes the item's names and its reverse claims, each with the item's classes, to `sensitivity_retired`. The recheck of each former citer then seeds from those rows.

Alternatives: three sliced phases with a `suspect` mark (rejected: one transaction per recheck is simpler, and a hub's cone fits in one transaction under the store thread's slice); growth over a budget across ticks (rejected: it adds an unsettled state on every hub label for no measured gain; the drill decides whether a budget returns).

### D4. The store thread settles row debt

A trigger records each row write's debt in the item transaction. The store thread settles pending rows in its background tick. The history companion keeps former row classes, claims, and collection floors. A rebuild recovers the floors from immutable manifest versions, beginning with the row's creation transaction. A floor that changed between row versions still protects its history.

Under a class policy, a restricted write proves the rows that it writes in its own item transaction. Only that collection's owed rows count against the bulk write limit. The store derives rows at most one row version and one manifest revision past their last proof, and then repeats the release check. Rows that owed their proof before the write are the background tick's. So are the rows of a collection with more owed rows than the limit, and a row further behind its proof. These checks bound the versions examined. The store-load drill measures the cost of graph propagation.

Alternative: prove the collection's earlier debt before the start check (rejected: a Records write runs that check first in a preparation snapshot that the store rolls back, so a proof made there does not persist; a separate commit before preparation adds a second write path to save one retry).

The release check at the start of a write reads the collection's rows as the store last proved them. The check before commit also reads the rows that the write proved. The write binds each row's Sources before it proves the row, because a later binding owes the row again. So an import batch's authority check, which runs after the proof in the same transaction, reads the rows as proved. A row waits for its proof when the store has yet to prove its classes, or when a pending change may grow them. The check judges a waiting row on the classes that it holds now, none for a row never proven: only a recheck shrinks proven classes, so they stay the floor. When only waiting rows stop either check, and their current classes would not withhold them, the write refuses with the retryable `COLLECTION_STORE_BUSY` outcome. Its message says that the store is still deciding which rows inherit a class. So a row that the owner just wrote makes a restricted write to its collection retry until the tick proves it. A row that its proven classes or any other input withhold keeps the content-free `COLLECTION_NOT_FOUND` refusal, inside an unsettled window as outside it. A vault without lineage tables never takes the retryable outcome, because no tick would prove its rows.

The retry outcome tells the writer that each row that stops the write waits for its proof, and that its current classes would not withhold it. A retry can end in `COLLECTION_NOT_FOUND`: the proof gave a waiting row, or the write's own new row, a class that is withheld from the writer. The content-free refusal tells the writer the same once lineage settles, so the wait adds only its timing. Neither outcome names a row or a class.

Owed rows in another collection do not count against the write's limit. They stop the write only when they leave the vault's lineage unsettled (D7), above the overlay's bound of 2,048 owed rows. Then every restricted Records write answers with the retry outcome, an append to an empty collection included, because no new row can be proven against an unsettled vault. The same holds in every other window in which D7 refuses a filtering read with the retry outcome.

These write paths give the retry outcome: Records appends, updates, deletes and bulk upserts through the collection writer, and an import start. An import job pauses host-locally as `store_unavailable` with the code `IMPORT_LINEAGE_PENDING`, its status names the lineage wait, and a later tick resumes it. Its continuation refuses with that retryable code. Collection create and migration recovery keep the content-free refusal: a created collection holds no rows yet. The projection sweep keeps it too, and skips that one collection.

A row read from, or citing, a file with no memory identity has unknown classes, so a caller from whom a class policy withholds anything can never write it, and no retry helps. An import start from such a file, its continuation and batches, and a Records append or update that cites one refuse with the non-retryable `SOURCE_IDENTITY_REQUIRED`, which names the fix: the owner runs the write, or the file is saved as a Source first. A bulk upsert rejects each row that cites one with the same code, as it rejects any other invalid row.

### D5. The kernel withholds what it cannot prove

`MetadataSubject` gains `sensitivity`, which is `None` when not supplied. Under a class scope, `None` or the unknown marker raises `MembershipUnresolved`. A class scope's match is not selection for the residual scope. A parent evaluated for inheritance, the writer's own new bytes and the home check pass an explicit empty tuple, each with a one-line reason. The connector boundary's placement tests compare scope sets without class scopes, so a class scope restricts only.

A request-scoped lineage reader supplies stored classes through `prefetch(keys)`, one statement per key chunk, and compares the stored `content` with the page hash in hand. The facts batch joins the same columns. With no class scope, nothing reads lineage.

### D6. A changed class queues the row

The transaction that changes an item's effective classes adds the page's path and its scope children to the scope-set queue. The existing queue check refuses the row until the scope-set pass re-derives it with the new classes. The row's `sensitivity_generation` records the generation for inspection only.

### D7. Unsettled lineage refuses, and a write's reply withholds

A filtering read under a class policy refuses with the retry outcome when page derivation debt remains, the readiness mark is absent, the claim-rules digest differs, or the request overlay exceeds its bound. The overlay follows stored and retired names. It also checks recently written row identities and view names before their edges exist. Pending changes widen the overlay when they could add a class, claim or name. Body edits that keep those facts use the existing edges. The overlay reads every pending page together, so the number of statements that it runs does not grow with the number of pending pages. Each filtering read still loads and parses the body of every pending page, up to the derivation cap of 256 pages.

### D8. Only the owner removes a class label under a class policy

The write boundary compares the stored own classes with the proposed bytes and refuses a removal by any other principal by name.

## Risks / Trade-offs

The hosted store-load drill (task 6.2) decides the first three choices below. It runs before store mode becomes the default for new vaults and before a Cloud canary takes store mode. Vaults that already opted into store mode pay the lineage write cost from the release that ships this change, before the drill runs: lineage is kept in every store vault, with or without a class scope.

- The store-load drill measures store-thread and item-transaction costs. If page writes exceed the run-to-run spread, move page lineage to the background tick and withhold pages until it runs.
- The class-hub drill must measure restricted row publications with the canonical `governed-write-hold` instrument. Accept only with at least the bar's minimum sample count and a p99 within the bar. If the in-transaction row proof causes a breach, move its graph propagation to the background tick. The item transaction must still prove the affected row from pinned inputs or refuse publication.
- If row triggers exceed the Records spread, record one debt entry per transaction and resolve it through `audit_effects`. If filtering refusals exceed 1% in the contended cell, narrow the overlay to affected item and class pairs.
- Each filtering read parses the body of every page that waits for derivation, up to 256 pages. The drill measures the filtering-read p99 at that cap. If it breaches the read bar, a page commit should record its claims and names for the overlay.
- Name-based resolution over-restricts where names collide. It cannot under-restrict.
- A vault rebuilt from Markdown alone loses retired names and retired claims, and file mode keeps no lineage.
- History over-restricts: a row that ever cited a classified source keeps its earlier versions restricted.
- A removal retires every class that the item holds at that moment, provisional ones included. Suppose the owner removes a page's label and deletes the page before the recheck runs. Its retired names and retired claims then keep the class for good. Only the deferred owner operation that drops a retired name could lift it. This fails closed.
- The overlay decodes the stored values of each owed row in a collection that declares a symmetric inheriting link field, up to its bound of 2,048 rows per filtering read. The drill decides whether a row write should record its claim changes for the overlay instead.

## Migration Plan

The owner version bump runs the owner pass once per store vault. The pass derives every page and binary, queues a debt row for every Records row, and sets the readiness mark at once, while every row still owes its proof. Until the store thread drains that debt, a vault with more than 2,048 owed rows refuses each filtering read under a class policy with the retry outcome ("more saved rows wait for lineage than one read can check"). In that window every restricted Records write, an import batch included, also answers with the retry outcome (D4). A vault with fewer owed rows withholds each of them from filtering callers until the row tick derives it, and a restricted write to a collection that holds one retries until then. Behaviour changes only when an owner adds a class scope. Undo: the owner removes the class scope. After a code revert, the older build reads `sensitivity` as an unknown selector field and blocks the policy; its derivations leave debt rows that a roll-forward clears.
