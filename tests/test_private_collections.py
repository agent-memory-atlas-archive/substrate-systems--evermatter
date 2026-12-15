"""A member's private collection rows live in that member's namespace on the canonical store, and no other member sees,
counts or infers them. Every scenario runs through the real MCP door on a cell with one owner and two members."""

from __future__ import annotations

import pytest
from lifecycle_fixtures import records_manifest
from test_governed_workspace_claims import gateway_key as gateway_key  # noqa: F401
from test_private_memory import _grant_members, _plant
from test_workspace_members import ALICE, BOB, _deliver, _mcp, _outcome, _revision, _run
from test_workspace_members import coordinator_url as coordinator_url  # noqa: F401
from test_workspace_members import gateway as gateway  # noqa: F401
from test_workspace_members import membership_key as membership_key  # noqa: F401
from test_workspace_members import store_backend as store_backend  # noqa: F401
from test_workspace_members import store_cell as store_cell  # noqa: F401

from evermatter import activation_manifest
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


@pytest.fixture
def cell(vault, store_cell, membership_key, gateway, monkeypatch):
    """A cell on the canonical store at revision 5 whose members read the shared notes, and whose Bob may write shared
    pages. Alice may write her own namespace alone."""
    _grant_members(vault)
    rule = vault / f"Knowledge Base/_Governance/rules/{BOB}.yaml"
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


async def _record(client, gateway, actor, action, request_id=1, **arguments):
    return _outcome(await _mcp(client, gateway, actor, 5, "record_memory", {"action": action, **arguments}, request_id=request_id))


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
        return await _record(client, gateway, BOB, "create", manifest_path=BOBS_SHARED,
                             manifest_text=_sqlite(BOBS_ID, "Delivery events"), why="Bob's events")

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

    assert not any(failed for failed, _ in made), made
    assert {key: after[key] for key in after} == {key: before[key] for key in before}
