"""A workspace member's capture with no shared target is private memory that no other member can see, count or collide with.

Every scenario runs through the real MCP door on a cell with one owner and two members, on the canonical store.
"""

from __future__ import annotations

import json

import pytest
from _vault_backend import page_bytes, page_exists, page_paths, put_page
from test_governed_workspace_claims import gateway_key as gateway_key  # noqa: F401
from test_private_memory import (
    NOTES,
    SHARED_PAGE,
    _find,
    _grant_members,
    _plant,
)
from test_workspace_members import (
    ALICE,
    BOB,
    CONTEXT,
    OTHER_CONTEXT,
    OWNER,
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
from test_workspace_walls import MATTER_A, MATTER_B, _in, _select, _wall

from evermatter import activation_manifest
from evermatter.governance import principal as principal_module

SHARED_SOURCE = "Knowledge Base/Sources/Shared harbour survey.md"


@pytest.fixture
def cell(vault, store_cell, membership_key, gateway):
    """A cell on the canonical store at revision 5 whose members read the shared notes, with the activation manifest
    that a vault's first write installs."""
    _grant_members(vault)
    with principal_module.library_scope():
        activation_manifest.ensure_manifest(vault)
    _plant(vault, SHARED_PAGE, "The lantern note is shared with everyone.")
    app = store_cell(writes=True)

    async def scenario(client):
        return await _deliver(client, gateway, _revision(membership_key, 5))

    assert _run(app, scenario).status_code == 200
    return app


def _note(title, body):
    return {"title": title, "type": "insight", "unlinked_reason": "a private jotting",
            "content": f"# {title}\n\n## Observations\n\n- [finding] {body}\n"}


async def _save_note(client, gateway, actor, title, body):
    return _outcome(await _mcp(client, gateway, actor, 5, "create_note", _note(title, body)))


def _edit(page):
    return {"note": page, "why": "a correction", "action": "replace_text", "old_text": "one berth", "new_text": "two berths"}


def _private_pages(vault, actor):
    return page_paths(vault, f"{NOTES}/_Private/{actor}/")


def test_a_members_capture_with_no_target_lands_in_that_members_namespace_and_nobody_else_sees_it(cell, gateway, vault):  # noqa: F811
    """Catches a capture that lands in a shared folder: the note would then be found by every member, or the write
    would refuse a member who has no shared target to name."""

    async def scenario(client):
        saved = await _save_note(client, gateway, ALICE, "Dock sketch", "The dock sketch keeps one berth for dusk visitors.")
        seen = {}
        for actor in (ALICE, BOB, OWNER):
            seen[actor] = await _find(client, gateway, actor, 5, "dock sketch berth dusk")
        return saved, seen

    (failed, text), seen = _run(cell, scenario)

    assert not failed, text
    (page,) = _private_pages(vault, ALICE)
    assert page.startswith(f"{NOTES}/_Private/{ALICE}/")
    assert seen == {ALICE: ["Dock sketch"], BOB: [], OWNER: []}
    assert not _private_pages(vault, BOB) and not _private_pages(vault, OWNER)


def test_another_member_reads_a_private_page_by_its_exact_path_as_it_reads_an_absent_one(cell, gateway, vault):  # noqa: F811
    """Catches a refusal that tells apart a page that exists from one that does not: the answer would confirm that
    Alice holds a page there."""
    path = f"{NOTES}/_Private/{ALICE}/Insights/Dock sketch.md"
    absent = f"{NOTES}/_Private/{ALICE}/Insights/Quay sketch.md"

    async def scenario(client):
        await _save_note(client, gateway, ALICE, "Dock sketch", "The dock sketch keeps one berth for dusk visitors.")
        return (await _mcp(client, gateway, BOB, 5, "read_page", {"page": path}),
                await _mcp(client, gateway, BOB, 5, "read_page", {"page": absent}),
                await _mcp(client, gateway, BOB, 5, "edit_note", _edit(path)),
                await _mcp(client, gateway, BOB, 5, "edit_note", _edit(absent)))

    present_read, absent_read, present_edit, absent_edit = (_outcome(item) for item in _run(cell, scenario))

    assert page_exists(vault, path)
    assert present_read[1].replace("Dock", "Quay") == absent_read[1]
    assert present_edit[1].replace("Dock", "Quay") == absent_edit[1]


async def _save_source(client, gateway, actor, title, url, body):
    return _outcome(await _mcp(client, gateway, actor, 5, "save_source", {
        "title": title, "source_kind": "article", "url": url, "content": body, "why": "read for the harbour plan"}))


def test_a_members_save_collides_with_no_other_members_private_titles_or_sources(cell, gateway, vault):  # noqa: F811
    """Catches a name, title warning or duplicate check that counts another member's private pages: Bob's save of
    the same title and the same URL would then be numbered, warned about or merged, which tells him that Alice
    holds them. The control saves are the same calls with a title and URL that nobody holds."""

    async def scenario(client):
        await _save_note(client, gateway, ALICE, "Plan", "The plan keeps one berth for dusk visitors.")
        await _save_source(client, gateway, ALICE, "Harbour survey", "https://example.org/harbour", "A survey of the harbour berths.")
        return {
            "title": await _save_note(client, gateway, BOB, "Plan", "The plan keeps one berth for dusk visitors."),
            "title control": await _save_note(client, gateway, BOB, "Quay", "The plan keeps one berth for dusk visitors."),
            "url": await _save_source(client, gateway, BOB, "Harbour survey", "https://example.org/harbour", "A survey of the harbour berths."),
            "url control": await _save_source(client, gateway, BOB, "Quay survey", "https://example.org/quay", "A survey of the harbour berths."),
        }

    saved = _run(cell, scenario)

    def shape(pair, *swaps):
        text = pair[1]
        for old, new in swaps:
            text = text.replace(old, new)
        # A save's id and hash are its own, and the hint to look for more to keep comes once for each conversation.
        return {key: value for key, value in json.loads(text).items() if key not in {"id", "after_hash", "next_action"}}

    assert shape(saved["title"], ("Plan", "Quay")) == shape(saved["title control"])
    assert shape(saved["url"], ("Harbour survey", "Quay survey"), ("harbour-survey", "quay-survey"),
                 ("example.org/harbour", "example.org/quay")) == shape(saved["url control"])
    # Each name is the plain one: no number says that another member holds the name.
    assert _private_pages(vault, BOB) == [f"{NOTES}/_Private/{BOB}/Insights/Plan.md", f"{NOTES}/_Private/{BOB}/Insights/Quay.md"]
    sources = sorted(path.rsplit("/", 1)[1] for path in page_paths(vault, f"Knowledge Base/Sources/_Private/{BOB}/"))
    assert [name.split("-", 3)[3] for name in sources] == ["harbour-survey.md", "quay-survey.md"]


@pytest.fixture
def shared_source(vault):
    """The shared source that the cell's pages cite. A test lists it before `cell`, which moves the vault onto the store and
    serves it, because a page planted after that is a store commit that the projector writes out later, and that moves its mtime."""
    put_page(vault, SHARED_SOURCE, b"---\ntype: source\ntitle: Shared harbour survey\nsource_type: article\n---\nThe survey counts twelve berths.\n")


def _shared_tree(vault):
    """Every page and file that a member can reach outside a private namespace, as the bytes it holds. The governance
    and workflow records of the write itself are not reachable by a member, so they stay out."""
    unreachable = ("/_Private/", "/_Governance/", "/_Schema/")
    pages = {path: page_bytes(vault, path) for path in page_paths(vault, "Knowledge Base/")
             if not any(part in f"/{path}" for part in unreachable)}
    # A page that the store holds is read from the store, whatever file the projector has written for it by now; the
    # files that remain are what the store does not own.
    files = {path.relative_to(vault).as_posix(): path.read_bytes() for path in (vault / "Knowledge Base").rglob("*")
             if path.is_file() and not any(part in path.as_posix() for part in unreachable)
             and path.relative_to(vault).as_posix() not in pages}
    return files | pages


def test_a_private_note_that_cites_and_links_shared_pages_changes_nothing_another_member_sees(shared_source, cell, gateway, vault):  # noqa: F811
    """Catches an effect of a private write that lands in a shared page: the cited source would list Alice's note in
    its `ingested_into`, and the indexes and the log would count and name it, so Bob would see that it exists."""

    async def bob_sees(client):
        return (_outcome(await _mcp(client, gateway, BOB, 5, "read_page", {"page": SHARED_SOURCE})),
                _outcome(await _mcp(client, gateway, BOB, 5, "read_page", {"page": SHARED_PAGE})),
                await _find(client, gateway, BOB, 5, "survey twelve berths"),
                await _find(client, gateway, BOB, 5, "survey reading"))

    async def before(client):
        return await bob_sees(client)

    async def save(client):
        return await _save_cited_note(client, gateway)

    shared_before, seen_before = _shared_tree(vault), _run(cell, before)
    failed, text = _run(cell, save)
    shared_after, seen_after = _shared_tree(vault), _run(cell, before)

    assert not failed, text
    assert _private_pages(vault, ALICE)
    assert shared_after == shared_before
    assert seen_after == seen_before
    assert "Survey reading" not in seen_after[2] + seen_after[3]


async def _save_cited_note(client, gateway):
    outcome = _outcome(await _mcp(client, gateway, ALICE, 5, "create_note", {
        "title": "Survey reading", "type": "insight", "sources": ["Shared harbour survey"],
        "content": "# Survey reading\n\n## Observations\n\n- [finding] The survey counts twelve berths. "
                   "See [[Bob shared lantern]] and [[Shared harbour survey]].\n"}))
    return json.loads(outcome[1]).get("error") is not None, outcome[1]


@pytest.fixture
def walled_cell(vault, store_cell, membership_key, gateway):
    """Two walled matters, Alice and Bob reading them as the wall fixture grants, and the activation manifest."""
    _wall(vault)
    with principal_module.library_scope():
        activation_manifest.ensure_manifest(vault)
    app = store_cell(writes=True)

    async def scenario(client):
        return await _deliver(client, gateway, _revision(membership_key, 5))

    assert _run(app, scenario).status_code == 200
    return app


async def _titles(client, gateway, actor, query, **claims):
    _, text = _outcome(await _mcp(client, gateway, actor, 5, "search_memory", {"query": query}, request_id=103, **claims))
    return [hit["title"] for hit in json.loads(text).get("hits", [])]


def test_a_capture_in_a_matter_context_is_kept_for_that_matter_alone(walled_cell, gateway, vault):  # noqa: F811
    """Catches a matter capture filed under the actor alone: Alice's note from matter A would then come back in her
    context for matter B, and carry what she learned behind one wall into the other."""
    in_a, in_b = _in(CONTEXT), _in(OTHER_CONTEXT)

    async def scenario(client):
        await _select(client, gateway, ALICE, MATTER_A, in_a)
        await _select(client, gateway, ALICE, MATTER_B, in_b, request_id=101)
        saved = _outcome(await _mcp(client, gateway, ALICE, 5, "create_note", _note("Alpha berth", "The alpha berth keeps one gate."),
                                    request_id=102, **in_a))
        return (saved, await _titles(client, gateway, ALICE, "alpha berth gate", **in_a),
                await _titles(client, gateway, ALICE, "alpha berth gate", **in_b))

    saved, in_a_hits, in_b_hits = _run(walled_cell, scenario)

    (page,) = (path for path in page_paths(vault, f"{NOTES}/_Private/") if path.rsplit("/", 1)[1].startswith("Alpha berth"))
    assert page.removeprefix(f"{NOTES}/_Private/").split("/")[0] == f"{ALICE}~{MATTER_A.lower()}", saved
    assert "Alpha berth" in in_a_hits
    assert "Alpha berth" not in in_b_hits


def _edit_shared(page):
    return {"note": page, "why": "a correction", "action": "replace_text",
            "old_text": "shared with everyone", "new_text": "shared with the crew"}


def test_a_shared_page_is_written_by_the_owner_and_by_a_member_whose_rule_says_write_and_by_no_other(cell, gateway, vault):  # noqa: F811
    """Catches a member who writes a shared page by default, which makes every shared note editable by anyone who can
    read it, and an owner who loses its shared writes once it holds a namespace."""
    rule = vault / f"Knowledge Base/_Governance/rules/{ALICE}.yaml"
    rule.write_text(rule.read_text(encoding="utf-8") + "options:\n  write: true\n", encoding="utf-8")

    async def scenario(client):
        refused = _outcome(await _mcp(client, gateway, BOB, 5, "edit_note", _edit_shared(SHARED_PAGE)))
        unchanged = page_bytes(vault, SHARED_PAGE).decode("utf-8")
        by_alice = _outcome(await _mcp(client, gateway, ALICE, 5, "edit_note", _edit_shared(SHARED_PAGE)))
        edited = page_bytes(vault, SHARED_PAGE).decode("utf-8")
        put_page(vault, SHARED_PAGE, unchanged.encode("utf-8"))
        by_owner = _outcome(await _mcp(client, gateway, OWNER, 5, "edit_note", _edit_shared(SHARED_PAGE)))
        owned = page_bytes(vault, SHARED_PAGE).decode("utf-8")
        return refused, unchanged, by_alice, edited, by_owner, owned

    refused, unchanged, by_alice, edited, by_owner, owned = _run(cell, scenario)

    assert "shared with everyone" in unchanged and "WRITE_REFUSED" in refused[1], refused
    assert "shared with the crew" in edited, by_alice
    assert "shared with the crew" in owned, by_owner


def _move(old, new):
    return {"operation": "move", "old_path": old, "new_path": new}


def test_a_move_stays_in_the_movers_namespace_and_answers_another_members_path_as_an_absent_one(cell, gateway, vault):  # noqa: F811
    """Catches a move that carries a page across a namespace: Alice's page would land in Bob's namespace, or Bob would
    learn from a different refusal that a page of Alice's exists at the path he named."""

    async def scenario(client):
        await _save_note(client, gateway, ALICE, "Quay plan", "One berth.")
        (page,) = _private_pages(vault, ALICE)
        move = lambda actor, old, new: _mcp(client, gateway, actor, 5, "manage_memory_file", _move(old, new))  # noqa: E731
        absent = page.replace("Quay plan", "Dock plan")
        bobs = page.replace(ALICE, BOB)
        return (_outcome(await move(ALICE, page, bobs)), _outcome(await move(BOB, page, bobs)),
                _outcome(await move(BOB, absent, bobs.replace("Quay", "Dock"))),
                _outcome(await move(ALICE, page, page.replace("Insights", "Patterns"))))

    into_bob, from_alice, from_absent, own = _run(cell, scenario)

    assert "WRITE_REFUSED" in into_bob[1] and not _private_pages(vault, BOB)
    assert from_alice[1].replace("Quay", "Dock") == from_absent[1], (from_alice, from_absent)
    assert "Moved" in own[1] and _private_pages(vault, ALICE) == [
        f"{NOTES}/_Private/{ALICE}/Patterns/Quay plan.md"]


def test_a_file_collection_in_private_memory_is_refused_by_name_while_a_shared_one_follows_the_write_rule(cell, gateway, vault):  # noqa: F811
    """Catches a private file collection whose audit entry reaches the shared activity log: every member reads that log,
    so Bob would learn the collection's private path and title from it. A collection in the store writes no such entry,
    and `test_private_collections` proves it."""
    from lifecycle_fixtures import records_manifest

    manifest = records_manifest(join=False)
    create = lambda path: {"action": "create", "manifest_path": path, "manifest_text": manifest, "why": "events"}  # noqa: E731

    async def scenario(client):
        return (_outcome(await _mcp(client, gateway, ALICE, 5, "record_memory", create(
                    f"Knowledge Base/Records/_Private/{ALICE}/events/_collection.md"))),
                _outcome(await _mcp(client, gateway, ALICE, 5, "record_memory", create(
                    "Knowledge Base/Records/events/_collection.md"))))

    private, shared = _run(cell, scenario)

    assert "RECORD_AUDIT_UNAVAILABLE" in private[1] and "shared folder" in private[1], private
    assert "WRITE_REFUSED" in shared[1], shared
    assert not (vault / "Knowledge Base/Records").exists()
