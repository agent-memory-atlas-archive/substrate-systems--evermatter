"""The store's page views and the per-path chain agree on a workspace member's private namespace.

The HTTP scenarios of `test_private_memory` run on a file-mode vault, where only the per-path chain decides. A store-mode
vault decides in SQL, so this module holds that door to the same answers.
"""

from __future__ import annotations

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
