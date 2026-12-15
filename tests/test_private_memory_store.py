"""The store's page views and the per-path chain agree on a workspace member's private namespace.

The HTTP scenarios of `test_private_memory` run on a file-mode vault, where only the per-path chain decides. A store-mode
vault decides in SQL, so this module holds that door to the same answers.
"""

from __future__ import annotations

import uuid

import pytest
from test_managed_collections_migration import coordinator_url  # noqa: F401
from test_vault_store_admitted_view import all_paths, named, read_as, rewrite_scope, settle
from test_vault_store_migration import vault  # noqa: F401
from test_vault_store_read_write import stored, writer  # noqa: F401
from test_vault_store_readers import EXTERNAL, restrict_external
from test_vault_store_scope_sets import OPEN, SECRET, commit, page

from evermatter.governance import egress, workspace_authority
from evermatter.governance.principal import RequestPrincipal, WorkspaceMember

ALICE = "3c2b1a09-8f7e-4d6c-9b5a-4e3d2c1b0a9f"
BOB = "5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a"
LEFT = "7e6d5c4b-3a29-4180-9f7e-6d5c4b3a2918"
MATTER = "01arz3ndektsv4rrffq69g5fb9"
NOTES = "Knowledge Base/Notes"
MINE = f"{NOTES}/_Private/{ALICE}/Mine.md"
MINE_SECRET = f"{NOTES}/_Private/{ALICE}/Mine secret.md"
MINE_IN_MATTER = f"{NOTES}/_Private/{ALICE}~{MATTER}/Matter.md"
THEIRS = f"{NOTES}/_Private/{BOB}/Theirs.md"
THEIRS_SECRET = f"{NOTES}/_Private/{BOB}/Theirs secret.md"
# A restricted workspace member, who reads at the external audience: the pages that the policy withholds from that audience
# stay withheld, except the member's own namespace.
MEMBER = RequestPrincipal(audience_id="external", surface="mcp", workspace_member=WorkspaceMember(ALICE, "ctx", 1))


def _commit_all(writer):  # noqa: F811
    commit(writer, {
        OPEN: page("title: Open\ntype: note\n"),
        SECRET: page("title: Secret\ntags: [secret]\n"),
        MINE: page("title: Mine\ntype: note\n"),
        MINE_SECRET: page("title: Mine secret\ntags: [secret]\n"),
        MINE_IN_MATTER: page("title: Matter\ntype: note\n"),
        THEIRS: page("title: Theirs\ntype: note\n"),
        THEIRS_SECRET: page("title: Theirs secret\ntags: [secret]\n"),
    })


def _views_and_chain(root, readers=None):
    """What the page view and the per-path chain give the member: path to level, above none. `readers` names other
    namespaces than the member's own, as a context that holds a matter does."""
    def seen(snapshot):
        levels = egress.path_levels(root, egress.release_basis(root), all_paths(snapshot))
        return named(snapshot), {path: level for path, level in levels.items() if level >= 1}

    with pytest.MonkeyPatch.context() as patch:
        if readers is not None:
            patch.setattr(workspace_authority, "private_keys", lambda who: readers)
        return read_as(root, MEMBER, seen)


@pytest.mark.parametrize("stale", [False, True], ids=["current rows", "rows of an earlier policy epoch"])
def test_the_page_view_gives_a_namespace_to_its_reader_alone_as_the_chain_does(stored, writer, stale):  # noqa: F811
    """Catches a namespace that the SQL view leaves to the audience: the view would then release Bob's page to Alice, or
    hold Alice's own page to the external audience's ceiling, while the per-path chain said the opposite."""
    restrict_external(stored, 'tags: ["secret"]')
    _commit_all(writer)
    settle(stored, writer)
    if stale:
        # The policy edit moves the epoch, so each stored row of a keyed page takes the stale route.
        rewrite_scope(stored, "secret", "secret", ["secret", "other"])

    views, chain = _views_and_chain(stored)

    assert views == chain
    # The reader's own pages come at full level, a secret one included, because the owner audience reads them under
    # the reader's own ceiling; the matter namespace of the reader is not its own while the context holds no matter.
    assert {path for path in views if "/_Private/" in path} == {MINE, MINE_SECRET}
    assert all(views[path] == egress.LEVEL_FULL for path in (MINE, MINE_SECRET))
    assert OPEN in views and SECRET not in views


def test_a_work_context_that_holds_a_matter_reads_that_matters_namespace_too(stored, writer):  # noqa: F811
    """Catches a reader key set that stops at the actor: matter memory written under `actor~matter` must come back to
    its own context, and to no other."""
    restrict_external(stored, 'tags: ["secret"]')
    _commit_all(writer)
    settle(stored, writer)

    views, chain = _views_and_chain(stored, frozenset({ALICE, f"{ALICE}~{MATTER}"}))

    assert views == chain
    assert {path for path in views if "/_Private/" in path} == {MINE, MINE_SECRET, MINE_IN_MATTER}


def test_a_request_that_reads_no_namespace_sees_every_unkeyed_page_as_before(stored, writer):  # noqa: F811
    """Catches a view that changes what a caller without a member sees: its levels and its rows stay as they were."""
    restrict_external(stored, 'tags: ["secret"]')
    _commit_all(writer)
    settle(stored, writer)

    levels = read_as(stored, EXTERNAL, named)

    assert OPEN in levels and SECRET not in levels
    # No reader keys: the key of a page changes nothing, so a namespaced page answers as any page of its scopes.
    assert MINE in levels and THEIRS in levels and MINE_SECRET not in levels



def _partitions(writer, start, stop):  # noqa: F811
    """One page for each of the actors `start` to `stop`, every page in its own namespace and every one matching the query."""
    for first in range(start, stop, 250):
        commit(writer, {
            f"{NOTES}/_Private/{uuid.UUID(int=index + 1)}/Lantern plan {index}.md": page(f"title: Lantern plan {index}\ntype: note\n")
            for index in range(first, min(first + 250, stop))
        })


@pytest.mark.timeout(900)
def test_a_search_with_a_thousand_member_partitions_decides_and_opens_what_it_does_with_one(stored, writer, monkeypatch):  # noqa: F811
    """Catches a namespace gate that runs after the candidates are chosen: a reader's search would then decide and open
    every other member's matching page before it dropped it, and its cost would grow with the number of members."""
    from evermatter import find
    from evermatter.governance.principal import request_scope

    restrict_external(stored, 'tags: ["secret"]')
    commit(writer, {OPEN: page("title: Lantern open\ntype: note\n"), MINE: page("title: Lantern mine\ntype: note\n")})
    decided, opened = [], []
    scalar, resolve = egress._decide_path, find._resolve_page
    monkeypatch.setattr(egress, "_decide_path", lambda root, path, **kwargs: decided.append(path) or scalar(root, path, **kwargs))
    monkeypatch.setattr(find, "_resolve_page", lambda *args, **kwargs: opened.append(1) or resolve(*args, **kwargs))

    def measure():
        settle(stored, writer)
        find.clear_cache()
        decided.clear()
        opened.clear()
        with request_scope(MEMBER):
            hits = sorted(hit.path for hit in find.find(stored, query="lantern", mode="keyword", graph=False, limit=15))
        return hits, len(decided), len(opened)

    _partitions(writer, 0, 1)
    one = measure()
    _partitions(writer, 1, 1000)
    thousand = measure()

    assert one[0] == thousand[0] == sorted([OPEN, MINE])
    assert one[1:] == thousand[1:], (one, thousand)


def test_an_administrator_moves_and_deletes_a_removed_members_stored_pages_and_keeps_the_others(stored, writer, monkeypatch):  # noqa: F811
    """Catches an operation that lists a removed member's memory from folders alone: a store-mode vault holds its pages
    in the store, so a listing of files finds none, moves nothing and reports a clean result."""
    from test_workspace_members import OWNER, _hold

    from evermatter.collection_store import preview
    from evermatter.governance import principal as principal_module
    from evermatter.governance import private_memory

    gone = f"{NOTES}/_Private/{BOB}/Gone.md"
    gone_in_matter = f"{NOTES}/_Private/{BOB}~{MATTER}/Gone in matter.md"
    other = f"{NOTES}/_Private/{ALICE}/Mine.md"
    erased = f"{NOTES}/_Private/{LEFT}/Erased.md"
    commit(writer, {gone: page("title: Gone\ntype: note\n"), gone_in_matter: page("title: Gone in matter\ntype: note\n"),
                    other: page("title: Mine\ntype: note\n"), erased: page("title: Erased\ntype: note\n")})
    members = [{"actor": OWNER, "role": "owner"}, {"actor": ALICE, "role": "member"}]
    _hold(stored, 5, members, monkeypatch)
    owner = principal_module.owner_principal(surface="library")

    token = preview._BOUND.set((stored.resolve(), writer, False))
    try:
        with principal_module.request_scope(owner):
            counted = private_memory.preview(stored, owner, BOB, ALICE)["counts"]
            moved = private_memory.reassign(stored, owner, BOB, ALICE)
            deleted = private_memory.delete(stored, owner, LEFT)
            after = read_as(stored, owner, all_paths)
    finally:
        preview._BOUND.reset(token)

    assert counted == {"pages": 2, "attachments": 0, "matters": 1}
    assert (moved["status"], moved["counts"]) == ("complete", {"handled": 2, "remaining": 0})
    assert deleted["status"] == "complete" and erased not in after
    assert other in after and gone not in after and gone_in_matter not in after
    assert {path for path in after if "/_Private/" in path and path != other and f"/_Private/{ALICE}" in path} == {
        f"{NOTES}/_Private/{ALICE}/{moved['operation_id']}/Gone.md",
        f"{NOTES}/_Private/{ALICE}~{MATTER}/{moved['operation_id']}/Gone in matter.md"}
