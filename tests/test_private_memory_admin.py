"""An administrator's one-time reassignment or deletion of a removed member's private memory, through the real MCP door."""

from __future__ import annotations

import json

import pytest
from _vault_backend import page_bytes, page_paths
from test_governed_workspace_claims import cell_app as cell_app  # noqa: F401
from test_governed_workspace_claims import gateway_key as gateway_key  # noqa: F401
from test_private_memory import NOTES, _find, _read, open_planted
from test_workspace_members import ALICE, BOB, OWNER, STRANGER, _mcp, _outcome, _run
from test_workspace_members import coordinator_url as coordinator_url  # noqa: F401
from test_workspace_members import gateway as gateway  # noqa: F401
from test_workspace_members import membership_key as membership_key  # noqa: F401
from test_workspace_members import store_backend as store_backend  # noqa: F401
from test_workspace_members import store_cell as store_cell  # noqa: F401
from test_workspace_members import switched as switched  # noqa: F401
from test_workspace_members import unswitched as unswitched  # noqa: F401

LEFT = "5a4b3c2d-1e0f-4a9b-8c7d-6e5f4a3b2c1d"
MATTER = "01arz3ndektsv4rrffq69g5fb9"
FERRY = f"{NOTES}/_Private/{STRANGER}/Ferry timetable.md"
FERRY_IN_MATTER = f"{NOTES}/_Private/{STRANGER}~{MATTER}/Ferry matter.md"
SALT = f"{NOTES}/_Private/{LEFT}/Salt route.md"


async def _govern(client, gateway, actor, **arguments):
    """One governance call as `actor` at revision 5: the whole reply text, and its body (an error, or the result)."""
    _, text = _outcome(await _mcp(client, gateway, actor, 5, "govern_memory", {"operation": "private_memory", **arguments}))
    reply = json.loads(text)
    body = reply.get("error") or reply["diagnostics"]
    # A write that the store thread served nests its result in `leaf_result`, beside the derivation state.
    return text, body.get("leaf_result", body)


def _files(vault, key):
    return [path.rsplit("/", 1)[1] for path in page_paths(vault, f"{NOTES}/_Private/{key}/")]


@pytest.fixture
def served(vault, store_cell, membership_key, gateway):
    """`planted`, with the pages of a removed member and of a member that never joined, on a store that a thread serves."""
    return open_planted(vault, store_cell, membership_key, gateway, writes=True, extra=(
        (FERRY, "The ferry timetable lists one dawn crossing."),
        (FERRY_IN_MATTER, "The ferry matter lists one dawn deposit."),
        (SALT, "The salt route crosses one dry lake.")))


def test_an_administrator_reassigns_or_deletes_a_removed_members_memory_and_no_one_else_reads_it_move(vault, served, gateway):  # noqa: F811
    """Catches an operation that exposes the memory on the way: a preview that names a page leaks a title, a move that
    logs its path puts the page into the activity log that every member reads, and a reassignment that skips the removed
    member's matter namespace or hands the pages to the administrator leaves them readable by the wrong person."""
    async def scenario(client):
        steps = {}
        steps["member"] = await _govern(client, gateway, ALICE, private_action="preview", member=STRANGER)
        steps["current"] = await _govern(client, gateway, BOB, private_action="preview", member=ALICE)
        steps["preview"] = await _govern(client, gateway, BOB, private_action="preview", member=STRANGER, to_member=ALICE)
        steps["reassign"] = await _govern(client, gateway, BOB, private_action="reassign", member=STRANGER, to_member=ALICE)
        reassigned = f"{NOTES}/_Private/{ALICE}/{steps['reassign'][1]['operation_id']}/Ferry timetable.md"
        steps["alice"] = await _find(client, gateway, ALICE, 5, "ferry timetable dawn crossing")
        steps["alice reads"] = await _read(client, gateway, ALICE, 5, reassigned)
        steps["others"] = [await _find(client, gateway, actor, 5, "ferry timetable dawn crossing") for actor in (BOB, OWNER)]
        steps["delete"] = await _govern(client, gateway, OWNER, private_action="delete", member=LEFT)
        steps["deleted"] = [await _find(client, gateway, actor, 5, "salt route dry lake") for actor in (ALICE, BOB, OWNER)]
        return steps

    steps = _run(served, scenario)

    assert steps["member"][1]["code"] == "PRIVATE_MEMORY_ADMINISTRATOR_REQUIRED"
    assert steps["current"][1]["code"] == "PRIVATE_MEMORY_MEMBER_CURRENT"
    assert steps["preview"][1]["counts"] == {"pages": 2, "attachments": 0, "matters": 1}
    assert "Ferry" not in steps["preview"][0] and STRANGER not in steps["preview"][0]
    assert steps["reassign"][1]["status"] == "complete" and steps["reassign"][1]["counts"] == {"handled": 2, "remaining": 0}
    assert steps["alice"] == ["Ferry timetable"] and steps["others"] == [[], []]
    assert steps["alice reads"].startswith("The ferry timetable lists one dawn crossing.")
    assert steps["delete"][1]["status"] == "complete" and steps["deleted"] == [[], [], []]
    assert _files(vault, STRANGER) == [] and _files(vault, f"{STRANGER}~{MATTER}") == [] and _files(vault, LEFT) == []
    shared = "\n".join(page_bytes(vault, f"Knowledge Base/{name}").decode("utf-8") for name in ("log.md", "index.md"))
    assert [word for word in ("_Private", "Ferry", "Salt route", STRANGER, LEFT) if word in shared] == []
