"""A workspace member's private memory: found, read, counted and collided with by its owner alone.

Every scenario runs on a switched cell with one owner, one member and one administrator, through the real MCP door.
"""

from __future__ import annotations

import json
import sqlite3

import pytest
from _public_call import public_call
from _vault_backend import put_page
from test_governed_workspace_claims import TOKEN
from test_governed_workspace_claims import cell_app as cell_app  # noqa: F401
from test_governed_workspace_claims import gateway_key as gateway_key
from test_workspace_members import (
    ALICE,
    BOB,
    OWNER,
    RESIDUAL,
    SOLO,
    _deliver,
    _govern,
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

from evermatter.governance import policy, private_namespace
from evermatter.governance import principal as principal_module

NOTES = "Knowledge Base/Notes"
ALICE_PAGE = f"{NOTES}/_Private/{ALICE}/Harbour plan.md"
BOB_PAGE = f"{NOTES}/_Private/{BOB}/Quarry plan.md"
SHARED_PAGE = f"{NOTES}/Bob shared lantern.md"
WITHOUT_BOB = [{"actor": OWNER, "role": "owner"}, {"actor": ALICE, "role": "member"}]


def _audience(actor):
    return principal_module.normalize_audience(subject=actor, issuer=principal_module.MEMBER_ISSUER)


def _plant(vault, path, text):
    put_page(vault, path, f"---\ntype: note\n---\n{text}\n".encode())


def _grant_members(vault):
    """Every member reads the residual scope, the way a shared workspace's rules let its members read shared notes."""
    _govern(vault)
    rules = vault / "Knowledge Base/_Governance/rules"
    rules.mkdir(exist_ok=True)
    for rule_id, actor in (("01ARZ3NDEKTSV4RRFFQ69G5FD1", ALICE), ("01ARZ3NDEKTSV4RRFFQ69G5FD2", BOB)):
        (rules / f"{actor}.yaml").write_text(
            f"governance_version: 1\nid: {rule_id}\nscope_ids: [{RESIDUAL}]\naudience: \"{_audience(actor)}\"\nceiling: 6\n",
            encoding="utf-8")
    assert not policy.load(vault).blocked


def open_planted(vault, store_cell, membership_key, gateway, extra=(), *, writes=False):
    """A cell on the canonical store at revision 5, a shared page, one private page for each of Alice and Bob, and the
    `extra` pages. A cell that writes serves its store from a thread that owns the writer, so every page is planted first."""
    _grant_members(vault)
    _plant(vault, ALICE_PAGE, "The harbour plan keeps one quiet berth.")
    _plant(vault, BOB_PAGE, "The quarry plan keeps one loud blast.")
    _plant(vault, SHARED_PAGE, "The lantern note is shared with everyone.")
    for path, text in extra:
        _plant(vault, path, text)
    app = store_cell(writes=writes)

    async def scenario(client):
        return await _deliver(client, gateway, _revision(membership_key, 5))

    assert _run(app, scenario).status_code == 200
    return app


@pytest.fixture
def planted(vault, store_cell, membership_key, gateway):
    """A cell on the canonical store at revision 5, a shared page, and one private page for each of Alice and Bob."""
    return open_planted(vault, store_cell, membership_key, gateway)


async def _find(client, gateway, actor, revision, query):
    _, text = _outcome(await _mcp(client, gateway, actor, revision, "search_memory", {"query": query}))
    return [hit["title"] for hit in json.loads(text).get("hits", [])]


async def _read(client, gateway, actor, revision, path):
    _, text = _outcome(await _mcp(client, gateway, actor, revision, "read_page", {"page": path}))
    return json.loads(text).get("body")


def test_a_members_private_page_is_found_and_read_by_that_member_alone(planted, gateway):
    """Catches a namespace that admits by audience: the owner reads everything at the owner audience, so a gate
    that only compares audiences hands Alice's page to the owner and to Bob."""

    async def scenario(client):
        seen = {}
        for actor in (ALICE, BOB, OWNER):
            seen[actor] = (await _find(client, gateway, actor, 5, "harbour plan berth"),
                           await _read(client, gateway, actor, 5, ALICE_PAGE))
        return seen

    seen = _run(planted, scenario)

    assert seen[ALICE] == (["Harbour plan"], "The harbour plan keeps one quiet berth.\n")
    assert seen[BOB] == ([], None)
    assert seen[OWNER] == ([], None)


def test_a_removed_members_private_memory_stays_hidden_from_everyone_and_their_shared_page_stays(planted, membership_key, gateway):
    """Catches a removal that frees the namespace: once Bob is gone no member's own key matches his, so a gate that
    reads the current members alone would open his memory to the owner and to Alice."""

    async def scenario(client):
        assert (await _deliver(client, gateway, _revision(membership_key, 6, WITHOUT_BOB))).status_code == 200
        after_bob = {actor: (await _find(client, gateway, actor, 6, "quarry plan blast"),
                             await _find(client, gateway, actor, 6, "lantern note shared"))
                     for actor in (OWNER, ALICE)}
        assert (await _deliver(client, gateway, _revision(membership_key, 7, SOLO))).status_code == 200
        alone = (await _find(client, gateway, OWNER, 7, "harbour plan berth"),
                 await _find(client, gateway, OWNER, 7, "lantern note shared"))
        return after_bob, alone

    after_bob, alone = _run(planted, scenario)

    assert after_bob == {OWNER: ([], ["Bob shared lantern"]), ALICE: ([], ["Bob shared lantern"])}
    assert alone == ([], ["Bob shared lantern"])


def test_a_bearer_that_names_no_member_is_refused_once_private_memory_exists(vault, unswitched, membership_key, gateway):
    """Catches the one-member shortcut: a bearer with no claims is served as the owner, who would read a former
    member's private memory the moment the workspace shrank to one."""
    _plant(vault, ALICE_PAGE, "The harbour plan keeps one quiet berth.")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": dict(zip(
        ("name", "arguments"), public_call("search_memory", {"query": "harbour plan berth"}), strict=True))}).encode()

    async def scenario(client):
        await _deliver(client, gateway, _revision(membership_key, 1, SOLO))
        return await client.post("/mcp", content=body, headers={
            "accept": "application/json, text/event-stream", "content-type": "application/json",
            "mcp-protocol-version": "2025-11-25", "authorization": f"Bearer {TOKEN}"})

    failed, text = _outcome(_run(unswitched, scenario))

    assert failed and "member" in text and "Harbour plan" not in text


MATTER = "01ARZ3NDEKTSV4RRFFQ69G5FB9"


@pytest.mark.parametrize("path", [
    f"Knowledge Base/Notes/_Private/{ALICE}/a.md",
    f"Knowledge Base/Notes/_private/{ALICE.upper()}/a.md",
    f"_Private/{ALICE}/a/b.md",
    f"Knowledge Base/Notes/_Private/{ALICE}~{MATTER}/a.md",
    f"Knowledge Base/Notes/_Private/{ALICE}~{MATTER.lower()}/a.md",
    f"Knowledge Base/Notes/_Private/{ALICE}",
    f"Knowledge Base/Notes/_Private/{ALICE}/",
    f"Knowledge Base/Notes/x_Private/{ALICE}/a.md",
    f"Knowledge Base/Notes/_Private/not-a-key/_Private/{BOB}/a.md",
    f"Knowledge Base/Notes/_Private/{ALICE}x/a.md",
    f"Knowledge Base/Notes/_Private/{ALICE}~{MATTER}0/a.md",
    f"Knowledge Base/Notes/_Private/{ALICE}~/a.md",
    "Knowledge Base/\u0130/_PRIVATE/" + ALICE + "/a.md",
    "Knowledge Base/Notes/_Private\u212a/" + ALICE + "/a.md",
    "Knowledge Base/Notes/_Private/" + ALICE.replace("a", "\u0430", 1) + "/a.md",
    "Knowledge Base/Notes/_Private//a.md",
    "Knowledge Base/Notes/plain.md",
])
def test_the_store_index_and_the_python_reader_agree_on_the_namespace_of_a_path(path):
    """Catches two readings of one grammar: the store's index and the request's gate must name the same owner, or a
    spelling that one reads as another member's page, the other reads as shared."""
    connection = sqlite3.connect(":memory:")
    named = connection.execute(f"SELECT {private_namespace.sql_key('path')} FROM (SELECT ? AS path)", (path,)).fetchone()[0]

    assert named == private_namespace.key_of(path)
