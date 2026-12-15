"""Twin workspaces that differ only in what a member may not read give that member the same answers.

govern-workspaces-and-releases tasks 2.2 and 2.5: a shared workspace keeps three kinds of hidden corpus, another
member's private memory, a walled matter the work context does not hold and a scope the policy or the connector
denies. Each case builds two cells on the canonical store, the one a strict workspace runs on, whose vaults differ
only by that hidden corpus, and sends the same member requests to both through the signed HTTP door.
"""

from __future__ import annotations

import json
import shutil

import pytest
from _vault_backend import coordinator_url as coordinator_url
from _vault_backend import vault_backend as vault_backend
from conftest import FIXTURE_VAULT, initialize_vault_state_offline
from test_governed_workspace_claims import (
    gateway_key as gateway_key,  # noqa: F401 - the fixture `gateway` wraps
)
from test_viewer_map import _build as _build_graph
from test_workspace_members import (
    ALICE,
    BOB,
    CONTEXT,
    OTHER_CONTEXT,
    RESIDUAL,
    _deliver,
    _mcp,
    _outcome,
    _revision,
    _run,
)
from test_workspace_members import gateway as gateway
from test_workspace_members import membership_key as membership_key
from test_workspace_walls import FLEETS, MATTER_A, MATTER_B, _audience, _fleet, _in, _select

from evermatter import cloud_origin, find, server, state_migration
from evermatter.governance import connector_boundary, policy
from evermatter.governance.principal import library_scope

# The strict workspace runs on the canonical store. A file-backed cell reports no graph at all, which would make
# the graph comparison below equal for no reason.
pytestmark = pytest.mark.parametrize("vault_backend", ["store"], indirect=True)

DENIED = "01ARZ3NDEKTSV4RRFFQ69G5FC3"
PUBLIC = "01ARZ3NDEKTSV4RRFFQ69G5FC4"
INBOX = "01ARZ3NDEKTSV4RRFFQ69G5FC5"
PRIVATE = "Knowledge Base/Notes/_Private"
RESTRICTED_FLEET = "7b9f3c52-1d84-4e6a-a0c7-5e2d8f4b6a19"
HIDDEN_FLEETS = {"matter": ("bravo-fleet", FLEETS[MATTER_B], "Bravo Garage"),
                 "scope": ("restricted-fleet", RESTRICTED_FLEET, "Restricted Garage")}
HIDDEN_PAGES = {"matter": "Knowledge Base/Matters/bravo/Bravo berth.md", "scope": "Knowledge Base/Restricted/Restricted berth.md",
                "private": f"{PRIVATE}/{BOB}/Bob berth.md"}
# A reply's own clock and a served context's random identity differ between any two requests.
VOLATILE = {"served_context_id", "observed_at", "instance"}


def _page(vault, rel, text, front="type: note"):
    target = vault / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"---\n{front}\n---\n{text}\n", encoding="utf-8")


def _skill(vault, folder, name):
    _page(vault, f"{folder}/skills/{name}/SKILL.md", f"Berth steps for {name}.",
          f"name: {name}\ndescription: Plan the {name} berth.")


def _quays(vault, folder):
    """Thirty pages that repeat one word of the ranking query, so a corpus that counts them gives that word less weight."""
    for index in range(30):
        _page(vault, f"{folder}/Ledger {index}.md", f"Ledger {index}: quay quay quay.")


def _hidden(vault, hide):
    """The corpus only a reader who holds the hidden part may see."""
    folder = {"matter": "Knowledge Base/Matters/bravo", "scope": "Knowledge Base/Restricted",
              "private": f"{PRIVATE}/{BOB}"}[hide]
    page = HIDDEN_PAGES[hide]
    _page(vault, page, f"Harbour canary {hide} {hide}: the berth plan nobody else here may read.")
    _skill(vault, folder, f"{hide}-berth")
    _quays(vault, folder)
    if hide in HIDDEN_FLEETS:
        _fleet(vault, *HIDDEN_FLEETS[hide][:2], HIDDEN_FLEETS[hide][2])


def _build(vault, hide, *, armed):
    """A three-member policy that denies by default, one visible corpus and, when `hide` names one, the hidden corpus."""
    governance = vault / "Knowledge Base/_Governance"
    (governance / "scopes").mkdir(parents=True, exist_ok=True)
    (governance / "rules").mkdir(parents=True, exist_ok=True)
    (governance / "scopes/residual.yaml").write_text(
        f"governance_version: 1\nid: {RESIDUAL}\nresidual: true\ndefault_deny: true\n", encoding="utf-8")
    for scope_id, name, folder in ((MATTER_A, "Matter A", "alpha"), (MATTER_B, "Matter B", "bravo")):
        (governance / f"scopes/{folder}.yaml").write_text(
            f"governance_version: 1\nid: {scope_id}\nname: {name}\npaths: [\"Matters/{folder}/**\", \"Records/{folder}-fleet/**\"]\n"
            "default_deny: true\nwalled: true\n", encoding="utf-8")
    (governance / "scopes/denied.yaml").write_text(
        f"governance_version: 1\nid: {DENIED}\nname: Denied\npaths: [\"Restricted/**\", \"Records/restricted-fleet/**\"]\n"
        "default_deny: true\n", encoding="utf-8")
    # The shared notes sit in a scope of their own: an armed connector denies the residual scope to every default
    # reader, and the members read the notes through this one.
    (governance / "scopes/public.yaml").write_text(
        f"governance_version: 1\nid: {PUBLIC}\nname: Public\npaths: [\"Notes/**\"]\ndefault_deny: true\n", encoding="utf-8")
    # An armed connector routes its clients' captures into one inbox scope.
    (governance / "scopes/inbox.yaml").write_text(
        f"governance_version: 1\nid: {INBOX}\nname: Inbox\npaths: [\"Capture/**\"]\ndefault_deny: true\n", encoding="utf-8")
    # Armed, the connector's own denial hides the scope although both rules grant it. Unarmed, only the policy does,
    # and Bob alone holds it, so a control reader can see what Alice cannot.
    rules = {ALICE: f"{RESIDUAL}, {PUBLIC}, {MATTER_A}, {MATTER_B}" + (f", {DENIED}" if armed else ""),
             BOB: f"{RESIDUAL}, {PUBLIC}, {MATTER_A}, {DENIED}"}
    for rule_id, (actor, scopes) in zip(("01ARZ3NDEKTSV4RRFFQ69G5FD1", "01ARZ3NDEKTSV4RRFFQ69G5FD2"), rules.items(), strict=True):
        (governance / f"rules/{actor}.yaml").write_text(
            f"governance_version: 1\nid: {rule_id}\nscope_ids: [{scopes}]\naudience: \"{_audience(actor)}\"\nceiling: 6\n",
            encoding="utf-8")
    assert not policy.load(vault).blocked
    # What every reader of either twin may see. The two berth notes hold both words of the ranking query in mirrored
    # counts, so the weight of one word decides their order: a corpus that counts the hidden quay pages tips it. The
    # open page links pages that exist only in a twin that holds the hidden corpus.
    _page(vault, "Knowledge Base/Notes/harbour-open.md",
          "Harbour canary open: the shared berth calendar. See [[Bravo berth]], [[Restricted berth]] and [[Bob berth]].")
    _page(vault, "Knowledge Base/Notes/berth-one.md", "Quay quay quay pier berth.")
    _page(vault, "Knowledge Base/Notes/berth-two.md", "Pier pier pier quay berth, with a little more text around it.")
    _page(vault, "Knowledge Base/Reference/residual-note.md", "Residual canary: a page that only the residual scope holds.")
    _page(vault, "Knowledge Base/Matters/alpha/harbour.md", "Harbour canary alpha: the berth plan for the first client.")
    _skill(vault, "Knowledge Base/Matters/alpha", "alpha-berth")
    _fleet(vault, "alpha-fleet", FLEETS[MATTER_A], "Alpha Garage")
    _page(vault, f"{PRIVATE}/{ALICE}/Alice harbour.md", "Harbour canary alice: my own berth idea.")
    if hide:
        _hidden(vault, hide)


@pytest.fixture
def twin(tmp_path, monkeypatch, membership_key, gateway):
    """Build one cell on the canonical store; `observe` runs a member scenario against it and stops it."""
    monkeypatch.setenv(cloud_origin.WORKSPACE_CLAIMS_ENV, "1")
    monkeypatch.setattr(server, "load_dotenv", lambda *a, **k: None)

    def observe(name, hide, scenario, *, armed=False):
        vault = tmp_path / name
        monkeypatch.delenv(connector_boundary.CONFIG_ENV, raising=False)  # The twin before this one may have armed its own.
        shutil.copytree(FIXTURE_VAULT, vault)
        initialize_vault_state_offline(vault, source="twin workspace")
        monkeypatch.setenv("EVERMATTER_VAULT_PATH", str(vault))
        _build(vault, hide, armed=armed)
        if armed:
            config = tmp_path / f"{name}-boundary.json"
            boundary = {"version": 1, "default_denied_scope_ids": [RESIDUAL, DENIED, INBOX], "clients": [],
                        "capture_paths": ["Knowledge Base/Capture"]}
            config.write_text(json.dumps(boundary), encoding="utf-8")
            monkeypatch.setenv(connector_boundary.CONFIG_ENV, str(config))
            # Host maintenance arms the vault's requirement before the service may start on a connector boundary.
            state_migration.arm_connector_boundary_offline(
                vault, authority=state_migration.assert_offline_migration_authority(source="twin workspace"))
        _build_graph(vault)  # Builds the graph and moves the vault into the canonical store before the cell opens it.
        mcp = server.build_server(require_auth=True)
        app = mcp.http_app(stateless_http=True, json_response=True, middleware=server.http_middleware(mcp))
        try:
            async def run(client):
                delivery = await _deliver(client, gateway, _revision(membership_key, 5))
                assert delivery.status_code == 200, delivery.text
                with library_scope():  # What maintenance does in a live cell: the resolver a restricted map borrows is warm.
                    find.evict_resolver_caches(vault)
                    find.recall_resolver_snapshot(vault)
                return await scenario(client)
            return _run(app, run)
        finally:
            mcp._evermatter_local_runtime_activation._shutdown.set()

    return observe


def _stable(text):
    def strip(node):
        if isinstance(node, dict):
            return {key: strip(value) for key, value in node.items() if key not in VOLATILE}
        if isinstance(node, list):
            return [strip(item) for item in node]
        return node
    return strip(json.loads(text))


def _calls(hide):
    """One member request for each surface, aimed at the hidden corpus where the surface can name one."""
    hidden_fleet = HIDDEN_FLEETS.get(hide, (None, FLEETS[MATTER_B]))[1]
    return {
        "keyword search": ("search_memory", {"query": "harbour canary berth", "options": {"mode": "keyword"}, "limit": 10}),
        "ranked search": ("search_memory", {"query": "harbour canary berth", "limit": 10}),
        "ranked pair": ("search_memory", {"query": "quay pier", "limit": 10}),
        "recall": ("recall_context", {"turn": "harbour canary berth plan quay"}),
        "graph map": ("inspect_memory", {"operation": "graph.map"}),
        "graph neighbourhood": ("inspect_memory", {"operation": "connections.graph_context",
                                                   "arguments": {"path": "Knowledge Base/Notes/harbour-open.md"}}),
        "visible collection": ("query_records", {"collection": FLEETS[MATTER_A]}),
        "hidden collection": ("query_records", {"collection": hidden_fleet}),
        "collection catalogue": ("inspect_memory", {"operation": "records.describe"}),
        "export": ("inspect_memory", {"operation": "maintenance.export"}),
        "media": ("inspect_memory", {"operation": "media.status"}),
        "files": ("inspect_memory", {"operation": "files.overview"}),
        "hidden page": ("read_page", {"page": HIDDEN_PAGES[hide]}),
    }


async def _answer(client, gateway, actor, context, request_id, tool, arguments):
    """The tool's failure flag and stable answer; a tool that answers nothing gives None."""
    response = await _mcp(client, gateway, actor, 5, tool, arguments, request_id=request_id, **_in(context))
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    return result.get("isError", False), _stable(result["content"][0]["text"]) if result["content"] else None


async def _observations(client, gateway, hide, actor=ALICE, context=CONTEXT):
    """Every surface's answer to one member."""
    return {surface: await _answer(client, gateway, actor, context, 10 + index, tool, arguments)
            for index, (surface, (tool, arguments)) in enumerate(_calls(hide).items())}


@pytest.mark.parametrize("hide", ["matter", "scope", "private"])
def test_a_member_reads_the_same_answers_from_a_workspace_with_and_without_a_hidden_corpus(twin, gateway, hide):
    """Catches a surface that is not behind the member's admission: a graph, collection, method, export or media
    answer that counts, names or lists the hidden corpus tells a member that one exists, though its pages never
    appear in a search. The twin cells differ only by that corpus, so any difference is the leak."""

    async def scenario(client):
        assert not _outcome(await _select(client, gateway, ALICE, MATTER_A, _in(CONTEXT)))[0]
        return await _observations(client, gateway, hide)

    plain = twin("plain", None, scenario)
    shared = twin("shared", hide, scenario)
    # Equal answers prove nothing when each is empty, so the visible half must answer.
    visible = [hit["title"] for hit in plain["keyword search"][1]["hits"]]
    assert "harbour" in visible and "Alice harbour" in visible
    assert any(item["name"] == "alpha-berth" for item in plain["recall"][1]["skills"]["items"])
    assert plain["graph map"][1]["nodes"]
    assert plain["visible collection"][1]["returned"] == 3
    # A member meets these two refusals by design, so the twin must meet them alike.
    assert plain["hidden collection"][1]["error"]["code"] == "COLLECTION_NOT_FOUND"
    assert plain["export"][1]["error"]["code"] == "COLLECTION_STORE_OWNER_REQUIRED"
    assert shared == plain


async def _ranked(client, gateway, actor, context, *, request_id=50, query="quay pier"):
    """The titles of a member's keyword answer for the rare words, in rank order."""
    answer = await _answer(client, gateway, actor, context, request_id, "search_memory",
                           {"query": query, "limit": 10})
    return [hit["title"] for hit in answer[1]["hits"]]


@pytest.mark.parametrize("armed", [False, True], ids=["unarmed", "armed"])
@pytest.mark.parametrize("hide", ["matter", "scope", "private"])
def test_a_members_keyword_ranking_does_not_count_a_hidden_corpus(twin, gateway, hide, armed):
    """Catches ranking statistics taken over the whole vault: thirty hidden pages that repeat one word lower its
    weight and put a visible page that holds it below another that does not. The member then reads from the order
    that something it may not read exists. The control, a reader who may read the hidden pages, must see the order
    flip; otherwise the corpus tips nothing and the equal orders prove nothing."""

    async def plain_scenario(client):
        assert not _outcome(await _select(client, gateway, ALICE, MATTER_A, _in(CONTEXT)))[0]
        pair = await _ranked(client, gateway, ALICE, CONTEXT)
        return pair, await _ranked(client, gateway, ALICE, CONTEXT, query="residual canary")

    async def shared_scenario(client):
        assert not _outcome(await _select(client, gateway, ALICE, MATTER_A, _in(CONTEXT)))[0]
        member = await _ranked(client, gateway, ALICE, CONTEXT)
        if hide == "matter":
            assert not _outcome(await _select(client, gateway, ALICE, MATTER_B, _in(OTHER_CONTEXT), request_id=60))[0]
            return member, await _ranked(client, gateway, ALICE, OTHER_CONTEXT, request_id=61)
        # The connector's own denial hides the scope from Bob as well, so an armed vault has no reader to compare.
        reader = None if (hide == "scope" and armed) else await _ranked(client, gateway, BOB, CONTEXT, request_id=62)
        return member, reader

    plain, residual = twin("plain", None, plain_scenario, armed=armed)
    member, reader = twin("shared", hide, shared_scenario, armed=armed)
    # The boundary is armed only when it takes the residual scope from a default reader.
    assert bool(residual) != armed
    assert plain[:2] == ["berth one", "berth two"], "the visible pages must tie for the test to measure the hidden corpus"
    assert member == plain
    if reader is not None:
        assert reader[:2] == ["berth two", "berth one"]
