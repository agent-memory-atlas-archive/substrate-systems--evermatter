"""Retry scope of a shared workspace, through the real MCP route.

govern-workspaces-and-releases task 1.6: two members who send the same command through one client each get their own
write and never each other's result.
"""

from __future__ import annotations

import json

from _public_call import public_call
from test_governed_workspace_claims import _proof
from test_governed_workspace_claims import cell_app as cell_app  # noqa: F401
from test_governed_workspace_claims import gateway_key as gateway_key  # noqa: F401
from test_private_memory_writes import _note, _private_pages
from test_private_memory_writes import cell as cell  # noqa: F401
from test_workspace_members import (
    ALICE,
    BOB,
    OTHER_CONTEXT,
    _member_claims,
    _outcome,
    _run,
)
from test_workspace_members import coordinator_url as coordinator_url  # noqa: F401
from test_workspace_members import gateway as gateway  # noqa: F401
from test_workspace_members import membership_key as membership_key  # noqa: F401
from test_workspace_members import store_backend as store_backend  # noqa: F401
from test_workspace_members import store_cell as store_cell  # noqa: F401
from test_workspace_members import switched as switched  # noqa: F401
from test_workspace_members import unswitched as unswitched  # noqa: F401

from evermatter import cloud_origin, command_surface

KEY = command_surface.MCP_IDEMPOTENCY_META_KEY


async def _save(client, gateway, actor, arguments, *, key=None, revision=5, **claims):
    """One `create_note` of one member, with an explicit idempotency key when `key` is given."""
    # Full detail includes the replay marker used to distinguish a retry from a new save.
    name, arguments = public_call("create_note", {**arguments, "response_detail": "full"})
    params = {"name": name, "arguments": arguments}
    if key is not None:
        params["_meta"] = {KEY: key}
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}).encode()
    return _outcome(await client.post("/mcp", content=body, headers={
        "accept": "application/json, text/event-stream", "content-type": "application/json",
        "mcp-protocol-version": "2025-11-25",
        cloud_origin.ORIGIN_HEADER: _proof(gateway, {**_member_claims(actor, revision, body), **claims}, version=2),
    }))


def test_one_command_from_two_members_through_one_client_writes_once_for_each_and_returns_each_its_own_result(
        cell, gateway, vault):  # noqa: F811
    """Catches a retry scope that two members share: Bob's identical save would come back as Alice's replay, with
    Alice's page as its result and nothing written for Bob."""
    note = _note("Dock sketch", "The dock sketch keeps one berth for dusk visitors.")

    async def scenario(client):
        first = await _save(client, gateway, ALICE, note, key="one-key-from-one-client")
        second = await _save(client, gateway, BOB, note, key="one-key-from-one-client")
        other_context = await _save(client, gateway, ALICE, note, key="one-key-from-one-client", context_id=OTHER_CONTEXT)
        again = await _save(client, gateway, ALICE, note, key="one-key-from-one-client")
        return first, second, other_context, again

    first, second, other_context, again = _run(cell, scenario)

    answers = [json.loads(text) for _, text in (first, second, other_context, again)]
    assert not any(failed for failed, _ in (first, second, other_context, again))
    assert len({answer["id"] for answer in answers[:3]}) == 3  # one write for each member and each context
    assert answers[3]["id"] == answers[0]["id"] and answers[3].get("replayed")  # the same sender's retry replays
    assert not any(answer.get("replayed") for answer in answers[:3])
    assert len(_private_pages(vault, ALICE)) == 2 and len(_private_pages(vault, BOB)) == 1


