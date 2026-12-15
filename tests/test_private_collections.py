"""A member's private collection rows live in that member's namespace on the canonical store, and no other member sees,
counts or infers them. Every scenario runs through the real MCP door on a cell with one owner and two members."""

from __future__ import annotations

import asyncio
import json

import pytest
from _public_call import public_call
from _vault_backend import page_bytes, page_paths
from lifecycle_fixtures import records_manifest
from test_governed_workspace_claims import _proof
from test_governed_workspace_claims import gateway_key as gateway_key  # noqa: F401
from test_private_memory import _grant_members, _plant
from test_workspace_members import (
    ALICE,
    BOB,
    OWNER,
    SOLO,
    _deliver,
    _member_claims,
    _outcome,
    _revision,
    _run,
)
from test_workspace_members import coordinator_url as coordinator_url  # noqa: F401
from test_workspace_members import gateway as gateway  # noqa: F401
from test_workspace_members import membership_key as membership_key  # noqa: F401
from test_workspace_members import store_backend as store_backend  # noqa: F401
from test_workspace_members import store_cell as store_cell  # noqa: F401

from evermatter import (
    activation_manifest,
    automatic_collection,
    cloud_origin,
    command_surface,
    envelope,
)
from evermatter.collection_store import capability
from evermatter.governance import principal as principal_module

SHARED_PAGE = "Knowledge Base/Notes/Bob shared lantern.md"
PRIVATE = "Knowledge Base/Records/_Private"
BOBS_SHARED = "Knowledge Base/Records/events/_collection.md"
# The collections' ids, fixed so that a probe can name them.
BOBS_ID = "b0b0b0b0-b0b0-4b0b-8b0b-b0b0b0b0b0b0"
ALICES_EVENTS = "a11ce0a1-a11c-4e0a-8a11-a11ce0a1a11c"
ALICES_TIDES = "a11ce0a2-a11c-4e0a-8a11-a11ce0a2a11c"


def _sqlite(collection_id, title):
    """A Records manifest whose rows live in the store, as every new collection of a store vault does."""
    return (records_manifest(collection_id=collection_id, join=False)
            .replace("strategy: markdown-items\n  source: Events\n", "strategy: sqlite\n  source: Summary\n")
            .replace("title: Delivery events", f"title: {title}"))


def _event(day, title):
    return {"occurred_on": f"2026-12-{day:02d}", "title": title, "event_type": "arrival"}


def _open_cell(vault, store_cell, membership_key, gateway, monkeypatch, writers):
    """A cell on the canonical store at revision 5 whose members read the shared notes and whose `writers` may write
    shared pages. A member who is no writer may write their own namespace alone."""
    _grant_members(vault)
    for actor in writers:
        rule = vault / f"Knowledge Base/_Governance/rules/{actor}.yaml"
        rule.write_text(rule.read_text(encoding="utf-8") + "options:\n  write: true\n", encoding="utf-8")
    with principal_module.library_scope():
        activation_manifest.ensure_manifest(vault)
    _plant(vault, SHARED_PAGE, "The lantern note is shared with everyone.")
    app = store_cell(writes=True)
    # The served-store fixture releases the migration alone; a summary collection needs the release that creates it.
    monkeypatch.setattr(capability, "RELEASED", capability.RELEASED | {capability.RECORDS_SUMMARY_V1, capability.COLLECTION_VIEWS_V1})

    async def scenario(client):
        return await _deliver(client, gateway, _revision(membership_key, 5))

    assert _run(app, scenario).status_code == 200
    return app


@pytest.fixture
def cell(vault, store_cell, membership_key, gateway, monkeypatch):
    """The cell where only Bob may write shared pages, so Alice's collections are private ones."""
    return _open_cell(vault, store_cell, membership_key, gateway, monkeypatch, (BOB,))


async def _record(client, gateway, actor, action, key=None, revision=5, **arguments):
    """One `record_memory` call of one member, with an explicit idempotency key when `key` is given. A collection that
    an earlier write made is still publishing for a moment, and its refusal `COLLECTION_STORE_BUSY` says to retry the
    same call shortly, as a client does."""
    name, arguments = public_call("record_memory", {"action": action, **arguments})
    params = {"name": name, "arguments": arguments}
    if key is not None:
        params["_meta"] = {command_surface.MCP_IDEMPOTENCY_META_KEY: key}
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}).encode()
    for _ in range(30):
        outcome = _outcome(await client.post("/mcp", content=body, headers={
            "accept": "application/json, text/event-stream", "content-type": "application/json",
            "mcp-protocol-version": "2025-11-25",
            cloud_origin.ORIGIN_HEADER: _proof(gateway, _member_claims(actor, revision, body), version=2),
        }))
        if _code(outcome) != "COLLECTION_STORE_BUSY":
            return outcome
        await asyncio.sleep(1)
    return outcome


def _code(outcome):
    """The code of the refusal that an answer carries, or None for an answer that is not one: a refusal of the
    collection tools comes back as a reply with an `error`, and the call itself does not fail."""
    failed, text = outcome
    if failed:
        return "TOOL_FAILED"
    try:
        answer = json.loads(text)
    except ValueError:
        return None
    return answer.get("error", {}).get("code") if isinstance(answer, dict) else None


def _shared_tree(vault):
    """Every page outside a private namespace, with its bytes: what any member of the workspace can read."""
    return {path: page_bytes(vault, path) for path in page_paths(vault, "") if "/_Private/" not in path}


async def _bob_probes(client, gateway):
    """Everything that Bob can ask about collections, as the text of each answer."""
    ask = lambda action, **arguments: _record(client, gateway, BOB, action, **arguments)  # noqa: E731
    return {
        "inventory": await ask("inspect"),
        "own by title": await ask("query", collection="Delivery events"),
        "own title lookup": await ask("find_title", title="Delivery events"),
        "other title lookup": await ask("find_title", title="Harbour tides"),
        "other by title": await ask("query", collection="Harbour tides"),
        "other by id": await ask("query", collection=ALICES_EVENTS),
        "other history by id": await ask("history", collection=ALICES_EVENTS),
        "other create": await ask("create", manifest_path=f"{PRIVATE}/{ALICE}/events/_collection.md",
                                  manifest_text=_sqlite(BOBS_ID.replace("b0", "c0"), "Harbour tides"), why="a probe"),
    }


def test_a_private_collection_changes_nothing_another_member_asks_or_is_told(cell, gateway):  # noqa: F811
    """Catches a collection that another member's lookups, inventory, title index or errors can tell apart from an
    absent one: with Alice's private collections in place Bob's answers must equal the answers of the same cell
    before they existed."""

    async def bob_creates(client):
        made = await _record(client, gateway, BOB, "create", manifest_path=BOBS_SHARED,
                             manifest_text=_sqlite(BOBS_ID, "Delivery events"), why="Bob's events")
        # The title index follows the create by a moment; the comparison starts once Bob's own collection is found by title.
        for _ in range(60):
            if _code(await _record(client, gateway, BOB, "query", collection="Delivery events")) is None:
                break
            await asyncio.sleep(1)
        return made

    async def alice_creates(client):
        made = []
        for cid, title, path in ((ALICES_EVENTS, "Delivery events", "events"), (ALICES_TIDES, "Harbour tides", "tides")):
            made.append(await _record(client, gateway, ALICE, "create", manifest_path=f"{PRIVATE}/{ALICE}/{path}/_collection.md",
                                      manifest_text=_sqlite(cid, title), why="Alice's collection"))
        made.append(await _record(client, gateway, ALICE, "append", collection=ALICES_TIDES,
                                  item=_event(3, "Tide table"), item_key="a11ce0a3-a11c-4e0a-8a11-a11ce0a3a11c", why="a row"))
        return made

    async def probes(client):
        return await _bob_probes(client, gateway)

    _run(cell, bob_creates)
    before = _run(cell, probes)
    made = _run(cell, alice_creates)
    after = _run(cell, probes)

    assert [_code(outcome) for outcome in made] == [None] * 3, made
    assert {key: after[key] for key in after} == {key: before[key] for key in before}


def test_a_private_create_and_append_touch_no_shared_page_and_keep_their_retry_keys_to_their_own_namespace(cell, gateway, vault):  # noqa: F811
    """Catches a private write that reaches the shared tree (a log line, an index entry or a back-reference tells every
    member that the collection exists), and a retry key that two members share (Bob's identical call would come back as
    Alice's replay, or fail on her key)."""
    row = "a11ce0a3-a11c-4e0a-8a11-a11ce0a3a11c"
    mine = f"{PRIVATE}/{ALICE}/events/_collection.md"
    manifest = _sqlite(ALICES_EVENTS, "Delivery events")

    async def alice(client):
        steps = {"create": await _record(client, gateway, ALICE, "create", key="k-create", manifest_path=mine,
                                         manifest_text=manifest, why="Alice's events")}
        steps["append"] = await _record(client, gateway, ALICE, "append", key="k-append", collection=ALICES_EVENTS,
                                        item=_event(3, "Arrival"), item_key=row, why="a row")
        return steps

    async def replays(client):
        again = await _record(client, gateway, ALICE, "create", key="k-create", manifest_path=mine,
                              manifest_text=manifest, why="Alice's events")
        theirs = await _record(client, gateway, BOB, "create", key="k-create", manifest_path=BOBS_SHARED,
                               manifest_text=_sqlite(BOBS_ID, "Delivery events"), why="Bob's events")
        # The key of Alice's append, used by Bob on his own collection: his row lands, and nothing of hers comes back.
        bobs_row = await _record(client, gateway, BOB, "append", key="k-append", collection=BOBS_ID,
                                 item=_event(4, "Bob arrival"), item_key=BOBS_ID.replace("b0b0", "b1b1", 1), why="a row")
        return again, theirs, bobs_row

    before = _shared_tree(vault)
    made = _run(cell, alice)
    after = _shared_tree(vault)
    again, theirs, bobs_row = _run(cell, replays)

    assert [_code(outcome) for outcome in made.values()] == [None] * 2, made
    assert after == before
    assert _code(again) is None and json.loads(again[1])["replayed"] is True, again
    # Bob's calls under the same keys are his own writes, not Alice's replays.
    assert [_code(outcome) for outcome in (theirs, bobs_row)] == [None, None], (theirs, bobs_row)
    assert [json.loads(text).get("replayed") for _, text in (theirs, bobs_row)] == [None, None], (theirs, bobs_row)


WITHOUT_ALICE = [{"actor": OWNER, "role": "owner"}, {"actor": BOB, "role": "member"}]


def test_a_removed_members_collection_stays_hidden_when_the_owner_is_left_alone(cell, gateway, membership_key):  # noqa: F811
    """Catches a removal that frees the namespace: a workspace that shrinks to its owner stops restricting the owner
    once no page of a former member is left to hold the namespace, and a collection that only the collection table
    holds would then be read at the owner's audience."""

    async def scenario(client):
        made = await _record(client, gateway, ALICE, "create", manifest_path=f"{PRIVATE}/{ALICE}/tides/_collection.md",
                             manifest_text=_sqlite(ALICES_TIDES, "Harbour tides"), why="Alice's tides")
        row = await _record(client, gateway, ALICE, "append", collection=ALICES_TIDES, item=_event(3, "Tide table"),
                            item_key="a11ce0a3-a11c-4e0a-8a11-a11ce0a3a11c", why="a row")
        assert _code(made) is None and _code(row) is None, (made, row)
        assert (await _deliver(client, gateway, _revision(membership_key, 6, WITHOUT_ALICE))).status_code == 200
        assert (await _deliver(client, gateway, _revision(membership_key, 7, SOLO))).status_code == 200
        ask = lambda action, **arguments: _record(client, gateway, OWNER, action, revision=7, **arguments)  # noqa: E731
        return {"by id": await ask("query", collection=ALICES_TIDES), "by title": await ask("query", collection="Harbour tides"),
                "inventory": await ask("inspect")}

    answers = _run(cell, scenario)

    assert "Tide table" not in json.dumps(answers) and "Harbour tides" not in json.dumps(answers), answers
    assert _code(answers["by id"]) == "COLLECTION_NOT_FOUND", answers


def test_automatic_creates_count_per_namespace_so_a_refusal_never_reports_another_members_private_create(cell, gateway, monkeypatch, vault):  # noqa: F811
    """Catches a vault-wide count: Bob's refusal would report the collections that Alice created in her private
    namespace ("created 4" when he made two), which tells him that she made some."""
    monkeypatch.setattr(automatic_collection, "MAX_PER_WINDOW", 2)
    envelope.set_disposition("proactive_capture", "silent")

    def draft(title):
        return automatic_collection.minimal_manifest(vault, title, {"day": "2026-12-01"}, ["day"]).manifest_text

    async def create(client, actor, folder, title):
        return await _record(client, gateway, actor, "create", manifest_path=f"{folder}/{title}/_collection.md",
                             manifest_text=draft(title), why="a capture", automatic=True)

    async def scenario(client):
        bob = [await create(client, BOB, "Knowledge Base/Records", f"Bob list {n}") for n in range(2)]
        refused = await create(client, BOB, "Knowledge Base/Records", "Bob list 3")
        alice = [await create(client, ALICE, f"{PRIVATE}/{ALICE}", f"Alice list {n}") for n in range(2)]
        alice_refused = await create(client, ALICE, f"{PRIVATE}/{ALICE}", "Alice list 3")
        again = await create(client, BOB, "Knowledge Base/Records", "Bob list 3")
        return bob, refused, alice, alice_refused, again

    bob, refused, alice, alice_refused, again = _run(cell, scenario)

    assert [_code(outcome) for outcome in (*bob, *alice)] == [None] * 4, (bob, alice)
    assert _code(refused) == "AUTOMATIC_CREATION_REFUSED" and "created 2 collections" in refused[1], refused
    assert again == refused
    assert "your private memory created 2 collections" in alice_refused[1].lower(), alice_refused
