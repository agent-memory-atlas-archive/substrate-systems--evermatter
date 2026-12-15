"""First saves, the one shared item, and the exclusions that writes meet in a shared workspace.

govern-workspaces-and-releases task 2.1: every scenario runs through the real MCP door on a cell in file mode. The
private-memory modules prove where a member's own captures land and who may read them; these tests prove the
remaining claims: a personal workspace's first save, one shared item for every member, a write that a work context's
wall refuses, and a request that names another tenant.
"""

from __future__ import annotations

import json

import pytest
from _public_call import public_call
from _vault_backend import page_bytes, page_paths
from test_governed_workspace_claims import TOKEN
from test_governed_workspace_claims import cell_app as cell_app  # noqa: F401
from test_governed_workspace_claims import gateway_key as gateway_key  # noqa: F401
from test_private_memory import NOTES, SHARED_PAGE, _find, _grant_members
from test_private_memory_writes import _edit_shared, _note, _private_pages
from test_private_memory_writes import cell as cell  # noqa: F401
from test_private_memory_writes import walled_cell as walled_cell  # noqa: F401
from test_workspace_members import (
    ALICE,
    BOB,
    CONTEXT,
    OWNER,
    SOLO,
    _deliver,
    _mcp,
    _outcome,
    _revision,
    _run,
)
from test_workspace_members import coordinator_url as coordinator_url  # noqa: F401
from test_workspace_members import gateway as gateway  # noqa: F401
from test_workspace_members import membership_key as membership_key  # noqa: F401
from test_workspace_members import store_backend as store_backend  # noqa: F401
from test_workspace_members import store_cell as store_cell  # noqa: F401
from test_workspace_members import switched as switched  # noqa: F401
from test_workspace_members import unswitched as unswitched  # noqa: F401
from test_workspace_walls import MATTER_A, _in, _select
from test_workspace_walls import (
    walled as walled,  # noqa: F401 - the fixture `walled_cell` builds on
)

from evermatter import cloud_origin

FIRST_SAVE = f"{NOTES}/Insights/Dock sketch.md"
ALPHA_PAGE = "Knowledge Base/Matters/alpha/harbour.md"
BRAVO_PAGE = "Knowledge Base/Matters/bravo/harbour.md"
ABSENT_PAGE = "Knowledge Base/Matters/bravo/Absent.md"
PLAN_EDIT = {"why": "a correction", "action": "replace_text", "old_text": "berth plan", "new_text": "dock plan"}
JOINED = [{"actor": OWNER, "role": "owner"}, {"actor": ALICE, "role": "member"}]


async def _bearer(client, name, arguments):
    """One call of the bare cell bearer, which names no member."""
    name, arguments = public_call(name, arguments)
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": arguments}}).encode()
    return _outcome(await client.post("/mcp", content=body, headers={
        "accept": "application/json, text/event-stream", "content-type": "application/json",
        "mcp-protocol-version": "2025-11-25", "authorization": f"Bearer {TOKEN}"}))


async def _as_owner(client, gateway, revision, name, arguments):
    return _outcome(await _mcp(client, gateway, OWNER, revision, name, arguments))


def _titles(answer):
    return [hit["title"] for hit in json.loads(answer[1]).get("hits", [])]


@pytest.mark.parametrize("signed", [False, True], ids=["bare bearer", "signed owner"])
def test_a_personal_workspaces_first_save_lands_in_the_shared_tree_and_serves_a_member_who_joins(
        vault, unswitched, store_cell, membership_key, gateway, monkeypatch, signed):  # noqa: F811
    """Catches a one-member workspace that stops serving its owner as before. The signed owner treated as a restricted
    member cannot install the activation manifest, so the first save is refused. A cell that demands claims of the
    bare bearer once it holds a revision refuses the bearer's first save. The note must stay ordinary shared material
    that a member who joins later reads."""
    if signed:
        # The cell reads its switch on each request, so a personal workspace is signed from the first save.
        monkeypatch.setenv(cloud_origin.WORKSPACE_CLAIMS_ENV, "1")
    content = _note("Dock sketch", "The dock sketch keeps one berth for dusk visitors.")

    async def first_save(client):
        assert (await _deliver(client, gateway, _revision(membership_key, 1, SOLO))).status_code == 200
        if not signed:
            return await _bearer(client, "create_note", content), _titles(
                await _bearer(client, "search_memory", {"query": "dock sketch berth"}))
        return await _as_owner(client, gateway, 1, "create_note", content), _titles(
            await _as_owner(client, gateway, 1, "search_memory", {"query": "dock sketch berth"}))

    (failed, text), found = _run(unswitched, first_save)

    assert not failed and "error" not in json.loads(text), text
    assert (vault / FIRST_SAVE).is_file() and not (vault / NOTES / "_Private").exists()
    assert found == ["Dock sketch"]
    if not signed:
        return  # A second member needs a cell that reads member claims.
    _grant_members(vault)
    # A second member needs the canonical store, so the vault moves onto it, with the first save, before the member joins.
    joined = store_cell()

    async def after_joining(client):
        assert (await _deliver(client, gateway, _revision(membership_key, 2, JOINED))).status_code == 200
        return await _find(client, gateway, ALICE, 2, "dock sketch berth")

    # The first save is one shared item: the member who joins reads it where the owner left it.
    assert _run(joined, after_joining) == ["Dock sketch"]


def test_one_shared_item_serves_every_member_and_each_edit_of_it_reaches_all_of_them(cell, gateway, vault):  # noqa: F811
    """Catches a shared page that a member's edit forks or leaves stale for the others: a copy kept under the
    writer's namespace, or a cache kept for each reader, would show Bob and the owner the old text, or two items
    with two identities, instead of the one item that every eligible member reads."""
    rule = vault / f"Knowledge Base/_Governance/rules/{ALICE}.yaml"
    rule.write_text(rule.read_text(encoding="utf-8") + "options:\n  write: true\n", encoding="utf-8")

    async def read(client, actor):
        page = json.loads(_outcome(await _mcp(client, gateway, actor, 5, "read_page", {"page": SHARED_PAGE}))[1])
        return page["id"], page["body"], page["content_hash"]

    async def scenario(client):
        readers = (ALICE, BOB, OWNER)
        before = [await read(client, actor) for actor in readers]
        found_before = [await _find(client, gateway, actor, 5, "lantern note") for actor in readers]
        edited = _outcome(await _mcp(client, gateway, ALICE, 5, "edit_note", _edit_shared(SHARED_PAGE)))
        after = [await read(client, actor) for actor in readers]
        found_after = [await _find(client, gateway, actor, 5, "lantern note") for actor in readers]
        return before, found_before, edited, after, found_after

    before, found_before, edited, after, found_after = _run(cell, scenario)

    assert not edited[0], edited
    assert len({item[0] for item in before}) == 1 and len({item[0] for item in after}) == 1
    assert len(set(before)) == 1 and "shared with everyone" in before[0][1]
    assert len(set(after)) == 1 and "shared with the crew" in after[0][1]
    assert found_before == found_after == [["Bob shared lantern"]] * 3
    assert not _private_pages(vault, ALICE)
    assert [path.rsplit("/", 1)[1] for path in page_paths(vault, "") if "Bob shared lantern" in path] == ["Bob shared lantern.md"]


def test_a_context_bound_to_one_matter_may_not_write_the_other_matters_pages(walled_cell, gateway, vault):  # noqa: F811
    """Catches a write ceiling that lets a member edit what the member's work context may not read: a member who may
    write both matters would carry text from one client's matter into the other's, behind the wall that reads keep.
    The refusal must read as the one for a page that does not exist."""
    rule = vault / f"Knowledge Base/_Governance/rules/{ALICE}.yaml"
    rule.write_text(rule.read_text(encoding="utf-8") + "options:\n  write: true\n", encoding="utf-8")
    bravo_before = page_bytes(vault, BRAVO_PAGE)

    async def edit(client, page, request_id):
        return _outcome(await _mcp(client, gateway, ALICE, 5, "edit_note", {"note": page, **PLAN_EDIT},
                                   request_id=request_id, **_in(CONTEXT)))

    async def scenario(client):
        assert not _outcome(await _select(client, gateway, ALICE, MATTER_A, _in(CONTEXT)))[0]
        return await edit(client, ALPHA_PAGE, 7), await edit(client, BRAVO_PAGE, 8), await edit(client, ABSENT_PAGE, 9)

    own, other, absent = _run(walled_cell, scenario)

    assert not own[0] and "dock plan" in page_bytes(vault, ALPHA_PAGE).decode("utf-8")
    assert "WRITE_REFUSED" in other[1] and page_bytes(vault, BRAVO_PAGE) == bravo_before
    assert other == absent


def test_a_request_that_names_another_tenant_reads_and_writes_nothing(cell, gateway, vault):  # noqa: F811
    """Catches a cell that serves a signed member whose request names a tenant other than the workspace's: the same
    actor id would read the shared notes of the wrong tenant and save into its vault. The control requests, with the
    workspace's own tenant, show that the tenant claim alone made the difference."""
    stranger_tenant = OWNER  # Any canonical id that is not the workspace's tenant.

    async def calls(client, **claims):
        return (_outcome(await _mcp(client, gateway, ALICE, 5, "read_page", {"page": SHARED_PAGE}, **claims)),
                _outcome(await _mcp(client, gateway, ALICE, 5, "search_memory", {"query": "lantern"}, **claims)),
                _outcome(await _mcp(client, gateway, ALICE, 5, "create_note",
                                    _note("Dock sketch", "One berth."), **claims)))

    async def scenario(client):
        wrong = await calls(client, tenant_id=stranger_tenant)
        written = _private_pages(vault, ALICE)
        return wrong, written, await calls(client)

    wrong, written, right = _run(cell, scenario)

    assert all(failed and "authorization session is unavailable" in text for failed, text in wrong), wrong
    assert not written
    assert [failed for failed, _ in right] == [False] * 3
    assert _private_pages(vault, ALICE) == [f"{NOTES}/_Private/{ALICE}/Insights/Dock sketch.md"]
