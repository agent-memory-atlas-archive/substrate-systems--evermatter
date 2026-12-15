"""The destination half of a directed release: the recipient, the import and its idempotent outcome.

govern-workspaces-and-releases: the destination makes one age key per transfer, opens the source's ciphertext with it,
checks the manifest against its own import permission and lands the item in the permission's scope. The release
runs end to end between two disposable vaults. Each refusal must leave no item and no key that could still open one.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from _vault_backend import coordinator_url as coordinator_url  # noqa: F401
from _vault_backend import page_bytes, page_exists, page_paths, prepare_vault, remove_page
from _vault_backend import store_backend as store_backend  # noqa: F401
from conftest import FIXTURE_VAULT, initialize_vault_state_offline
from test_governed_release_source import (
    DESTINATION,
    DRAFT_TEXT,
    GOVERNANCE,
    OTHER_TRANSFER,
    PURPOSE,
    SERVED_TIMEOUT,
    TRANSFER,
    _approve,
    _grant_document,
    _owner_seal,
    _ticket,
    _write,
)
from test_governed_workspace_claims import (  # noqa: F401 - the fixtures that the imported ones request by name
    LOGIN,
    _digest,
    _proof,
    cell_app,
    gateway_key,
)
from test_workspace_members import (  # noqa: F401 - fixtures that these tests build on
    ALICE,
    BOB,
    SOLO,
    TENANT,
    _govern,
    _mcp,
    _outcome,
    _revision,
    _run,
    gateway,
    membership_key,
    store_cell,
)

from evermatter import cloud_origin, find_corpus, memory_refs, reserved_paths, vault, write_intake
from evermatter.governance import (
    membership,
    policy,
    release_import,
    release_transfer,
    workspace_members,
)
from evermatter.governance.decisions import decide
from evermatter.governance.principal import (
    library_scope,
    owner_principal,
    release_import_principal,
    request_scope,
)
from evermatter.vault_store import projector

RECIPIENT_ROUTE = "/release-import/{}/recipient"
IMPORT_ROUTE = "/release-import/{}/import"
SCOPE = "01ARZ3NDEKTSV4RRFFQ69G5FD0"
RULE = "01ARZ3NDEKTSV4RRFFQ69G5FD1"
PERMISSION = "01ARZ3NDEKTSV4RRFFQ69G5FD2"
SWITCH = "01ARZ3NDEKTSV4RRFFQ69G5FD3"
LESSONS = "Notes/Shared lessons"
ITEM = f"Knowledge Base/{LESSONS}/release-{TRANSFER}.md"
PARTNERS = "partners"
OUTSIDERS = "outsiders"
ANOTHER_WORKSPACE = "2b3c4d5e-6f70-4a81-92b3-c4d5e6f7a8b9"
PRIVATE_SCOPE = "01ARZ3NDEKTSV4RRFFQ69G5FD4"


# These wrap the imported fixtures under local names, so that ruff does not read each test's parameter as a redefinition.
@pytest.fixture
def proof_key(gateway):  # noqa: F811
    return gateway


@pytest.fixture
def revision_key(membership_key):  # noqa: F811
    return membership_key


def _reload() -> None:
    policy._CACHE.clear()
    policy._LAST_GOOD.clear()
    membership.clear_memo()


def _permit(vault_root: Path, *, workspace=TENANT, purpose=PURPOSE, scope=SCOPE, audience=PARTNERS) -> None:
    _grant_document(vault_root, PERMISSION, (
        f"governance_version: 1\nkind: import-permission\nid: {PERMISSION}\nsource_workspace: {workspace}\n"
        f"purpose: {purpose}\nscope_id: {scope}\naudience: {audience}\n"))
    _reload()


def _destination_policy(vault_root: Path) -> None:
    """A scope under `Notes/Shared lessons` that only partners read, and an import permission for the source."""
    _govern(vault_root)
    governance = vault_root / GOVERNANCE
    _write(governance, "scopes/lessons.yaml",
           f'governance_version: 1\nid: {SCOPE}\npaths: ["{LESSONS}/**"]\ndefault_deny: true\n')
    _write(governance, "rules/lessons-partners.yaml",
           f'governance_version: 1\nid: {RULE}\nscope_ids: ["{SCOPE}"]\naudience: {PARTNERS}\nceiling: 3\n')
    _permit(vault_root)


@pytest.fixture
def receiving(vault, revision_key, proof_key, monkeypatch):
    """A single-member destination that can settle import refusals without a store thread."""
    _destination_policy(vault)
    monkeypatch.setenv(cloud_origin.WORKSPACE_CLAIMS_ENV, "1")
    workspace_members.apply(vault, _revision(revision_key, 5, SOLO, tenant=DESTINATION))
    return vault


@pytest.fixture
def switched_cell(receiving, cell_app):  # noqa: F811
    """The HTTP app for the single-member destination."""
    return cell_app


@pytest.fixture
def served_cell(vault, revision_key, store_cell):  # noqa: F811
    """A destination cell that lands an item through the store thread."""
    _destination_policy(vault)
    app = store_cell(writes=True)
    workspace_members.apply(vault, _revision(revision_key, 5, tenant=DESTINATION))
    return app


@pytest.fixture
def importing(vault, served_cell):
    """A destination workspace whose cell serves its store: the item that an import lands is a store write."""
    return vault


@pytest.fixture
def source_vault(tmp_path, store_backend, revision_key, proof_key, monkeypatch):  # noqa: F811
    """A second vault, the source workspace, with an approved draft for the destination.

    Its store is staged, with no thread: the seal writes only the source's private state. A test that serves the
    destination lists that first, because the migration that serves it refuses while another holder has the writer lease.
    """
    root = tmp_path / "source-vault"
    shutil.copytree(FIXTURE_VAULT, root)
    initialize_vault_state_offline(root, source="canonical vault fixture")
    _govern(root)
    _approve(root)
    monkeypatch.setenv(cloud_origin.WORKSPACE_CLAIMS_ENV, "1")  # a second member needs the switch
    store_backend()
    prepare_vault(root)
    workspace_members.apply(root, _revision(revision_key, 5))
    return root


def _sealed(recipient: str, content: bytes = DRAFT_TEXT.encode(), **manifest) -> bytes:
    """What the source's seal makes: a manifest, a newline and the approved bytes, encrypted to the destination's recipient."""
    head = {"transfer_id": TRANSFER, "source_workspace": TENANT, "destination_workspace": DESTINATION,
            "purpose": PURPOSE, "content_sha256": hashlib.sha256(content).hexdigest(), **manifest}
    plain = json.dumps(head, sort_keys=True, separators=(",", ":")).encode() + b"\n" + content
    return subprocess.run(["age", "-r", recipient], input=plain, capture_output=True, check=True).stdout


def _recipient(root: Path, transfer=TRANSFER, workspace=TENANT, purpose=PURPOSE) -> str:
    return release_import.recipient(root, transfer, workspace, json.dumps({"purpose": purpose}).encode())["recipient"]


def _import(root: Path, ciphertext: bytes, transfer=TRANSFER, workspace=TENANT) -> dict:
    return release_import.import_release(root, transfer, workspace, ciphertext)


def _held(root: Path) -> list[str]:
    return sorted(path.name for path in release_import.state_dir(root).iterdir())


def _items(root: Path) -> list[str]:
    """The release items the vault holds, in the backend that serves it: an item that the store holds has no file until it is projected."""
    return [path for path in page_paths(root, "") if Path(path).name.startswith("release-")]


def _scopes_of(root: Path, relative: str) -> frozenset[str]:
    held = reserved_paths.read_generic_bytes(root, relative)
    page = find_corpus.parse_page(root / relative, held.mtime, root, content=held.data, resolved_relative=relative)
    return membership.evaluate_subject(root, membership.markdown_subject(page), policy.load(root))


def _failed(answer: dict, code: str, root: Path) -> None:
    """The destination answered `failed`, kept no item, and discarded the key that could have opened the release."""
    assert answer["outcome"] == "failed", answer
    record = json.loads((release_import.state_dir(root) / f"transfer-{TRANSFER}.json").read_text())
    assert (record["state"], record["code"]) == ("failed", code)
    assert _held(root) == [f"transfer-{TRANSFER}.json"]
    assert _items(root) == []


# ---------------------------------------------------------------- the release end to end


def _headers(proof_key, transfer, workspace, body, **claims):
    return {cloud_origin.ORIGIN_HEADER: _proof(proof_key, {
        **LOGIN, "target_sha256": _digest(transfer.encode()), "source_workspace_sha256": _digest(workspace.encode()),
        "request_sha256": _digest(body), **claims}, version=1, purpose="release-import")}


async def _post(
    client, proof_key, route, body, *, transfer=TRANSFER, workspace=TENANT,
    proves_transfer=None, proves_workspace=None, proves_body=None,
):
    """The control plane's request: its proof binds the transfer, the source workspace and the body unless a `proves_` says otherwise."""
    headers = _headers(
        proof_key, proves_transfer or transfer, proves_workspace or workspace,
        body if proves_body is None else proves_body)
    return await client.post(route.format(transfer), params={"source_workspace": workspace}, content=body, headers=headers)


async def _ask(client, proof_key, purpose=PURPOSE, **options):
    return await _post(client, proof_key, RECIPIENT_ROUTE, json.dumps({"purpose": purpose}).encode(), **options)


@pytest.mark.timeout(SERVED_TIMEOUT)
def test_a_release_travels_between_two_workspaces_and_lands_in_the_permitted_scope(
    importing, source_vault, served_cell, proof_key
):
    async def scenario(client):
        asked = await _ask(client, proof_key)
        assert asked.status_code == 200, asked.text
        recipient = asked.json()["recipient"]
        release_transfer.accept_ticket(source_vault, TRANSFER, _ticket((recipient, None)))
        _owner_seal(source_vault)
        ciphertext = release_transfer.collect(source_vault, TRANSFER)
        delivered = await _post(client, proof_key, IMPORT_ROUTE, ciphertext)
        assert delivered.status_code == 200, delivered.text
        release_transfer.report_outcome(source_vault, TRANSFER, json.dumps({"outcome": delivered.json()["outcome"]}).encode())
        return delivered

    delivered = _run(served_cell, scenario)

    assert delivered.json() == {"transfer_id": TRANSFER, "outcome": "imported"}
    assert _items(importing) == [ITEM]
    text = page_bytes(importing, ITEM).decode()
    frontmatter, body, _ = vault.parse_frontmatter(text)
    assert body.strip() == DRAFT_TEXT.strip()
    # The item names no owner and nothing of the source; its scope is the permission's alone.
    assert set(frontmatter) == {memory_refs.ID_FIELD}
    assert TENANT not in text and DESTINATION not in text
    scopes = _scopes_of(importing, ITEM)
    loaded = policy.load(importing)
    assert scopes == {SCOPE}
    assert decide(scopes, audience=PARTNERS, policy=loaded).level > 0
    assert decide(scopes, audience=OUTSIDERS, policy=loaded).level == 0
    # The key is gone and the record keeps the outcome and the item.
    assert _held(importing) == [f"transfer-{TRANSFER}.json"]
    record = json.loads((release_import.state_dir(importing) / f"transfer-{TRANSFER}.json").read_text())
    assert (record["state"], record["item_path"], record["item_ref"]) == (
        "imported", ITEM, memory_refs.memory_ref(frontmatter[memory_refs.ID_FIELD]))
    assert _as_owner(release_transfer.status, source_vault)["state"] == "imported"


def _as_owner(read, root: Path) -> dict:
    """What the workspace owner reads of this transfer, through the library's own scope."""
    with library_scope(), reserved_paths._owner_authority_scope("govern_memory"):
        return read(root, TRANSFER, owner_principal(surface="library"))


@pytest.mark.timeout(SERVED_TIMEOUT)
def test_only_a_destination_administrator_reads_the_outcome_of_a_transfer(importing, served_cell, proof_key):
    _import(importing, _sealed(_recipient(importing)))

    async def scenario(client):
        arguments = {"operation": "release-status", "transfer_id": TRANSFER}
        as_member = await _mcp(client, proof_key, ALICE, 5, "govern_memory", arguments, tenant_id=DESTINATION)
        as_administrator = await _mcp(client, proof_key, BOB, 5, "govern_memory", arguments, tenant_id=DESTINATION)
        return as_member, as_administrator

    as_member, as_administrator = (_outcome(item) for item in _run(served_cell, scenario))

    assert as_member[0] and "cannot release or read releases" in as_member[1]
    assert not as_administrator[0]
    item_ref = memory_refs.memory_ref(vault.parse_frontmatter(page_bytes(importing, ITEM).decode())[0][memory_refs.ID_FIELD])
    assert "This workspace imported the release." in as_administrator[1] and item_ref in as_administrator[1]
    assert TENANT not in as_administrator[1]


# ---------------------------------------------------------------- step 1: the recipient


@pytest.mark.parametrize(
    "asked", [{"workspace": ANOTHER_WORKSPACE}, {"purpose": "another-purpose"}], ids=["another source", "another purpose"])
def test_no_import_permission_for_the_source_and_purpose_refuses_the_recipient_and_makes_no_key(
    receiving, switched_cell, proof_key, asked
):
    async def scenario(client):
        return await _ask(client, proof_key, **asked)

    refused = _run(switched_cell, scenario)

    assert (refused.status_code, refused.json()["code"]) == (409, "RELEASE_NO_PERMISSION")
    assert "Ask an administrator" in refused.json()["fix"]
    assert _held(receiving) == []


def test_imports_switched_off_refuse_the_recipient_whatever_the_permission_says(receiving, switched_cell, proof_key):
    _grant_document(receiving, SWITCH, f"governance_version: 1\nid: {SWITCH}\nkind: transfer-switch\ndirection: import\nenabled: false\n")
    _reload()

    async def scenario(client):
        return await _ask(client, proof_key)

    refused = _run(switched_cell, scenario)

    assert (refused.status_code, refused.json()["code"]) == (409, "RELEASE_IMPORTS_OFF")
    assert _held(receiving) == []


def test_a_vault_with_no_membership_revision_is_not_a_workspace_and_makes_no_key(vault, proof_key):
    _destination_policy(vault)

    with pytest.raises(release_transfer.ReleaseRefused) as refused:
        _recipient(vault)

    assert refused.value.code == "RELEASE_NOT_A_WORKSPACE"
    assert _held(vault) == []


def test_asking_again_for_a_transfer_answers_the_same_recipient_and_keeps_one_key(receiving):
    first, again = _recipient(receiving), _recipient(receiving)

    assert first == again and first.startswith("age1")
    assert sorted(name.split("-")[0] for name in _held(receiving)) == ["key", "transfer"]


def test_a_transfer_that_holds_a_key_for_one_source_and_purpose_refuses_a_request_for_another(receiving):
    _recipient(receiving)
    second = ANOTHER_WORKSPACE
    _grant_document(receiving, "01ARZ3NDEKTSV4RRFFQ69G5FD4", (
        f"governance_version: 1\nkind: import-permission\nid: 01ARZ3NDEKTSV4RRFFQ69G5FD4\nsource_workspace: {second}\n"
        f"purpose: {PURPOSE}\nscope_id: {SCOPE}\naudience: {PARTNERS}\n"))
    _reload()

    with pytest.raises(release_transfer.ReleaseRefused) as refused:
        _recipient(receiving, workspace=second)

    assert refused.value.code == "RELEASE_RECIPIENT_CONFLICT"


def test_two_permissions_for_one_source_and_purpose_refuse_the_recipient_instead_of_picking_one(receiving):
    _grant_document(receiving, "01ARZ3NDEKTSV4RRFFQ69G5FD5", (
        f"governance_version: 1\nkind: import-permission\nid: 01ARZ3NDEKTSV4RRFFQ69G5FD5\nsource_workspace: {TENANT}\n"
        f"purpose: {PURPOSE}\nscope_id: {SCOPE}\naudience: {OUTSIDERS}\n"))
    _reload()

    with pytest.raises(release_transfer.ReleaseRefused) as refused:
        _recipient(receiving)

    assert refused.value.code == "RELEASE_PERMISSION_AMBIGUOUS"
    assert _held(receiving) == []


@pytest.mark.timeout(SERVED_TIMEOUT)
def test_a_delivery_from_another_source_than_the_one_that_asked_for_the_key_is_refused_and_keeps_the_transfer_open(importing):
    ciphertext = _sealed(_recipient(importing))

    with pytest.raises(release_transfer.ReleaseRefused) as refused:
        _import(importing, ciphertext, workspace=ANOTHER_WORKSPACE)

    assert refused.value.code == "RELEASE_SOURCE_MISMATCH"
    assert _import(importing, ciphertext) == {"transfer_id": TRANSFER, "outcome": "imported"}
    with pytest.raises(release_transfer.ReleaseRefused) as closed_refused:
        _import(importing, ciphertext, workspace=ANOTHER_WORKSPACE)
    assert closed_refused.value.code == refused.value.code


@pytest.mark.timeout(SERVED_TIMEOUT)
def test_a_key_made_before_its_record_stopped_the_cell_is_the_key_that_the_retry_answers(importing, monkeypatch):
    real = release_import.private_state.write_record

    def lost(*arguments, **options):
        raise OSError("the cell stopped")

    monkeypatch.setattr(release_import.private_state, "write_record", lost)
    with pytest.raises(release_transfer.ReleaseRefused):
        _recipient(importing)
    monkeypatch.setattr(release_import.private_state, "write_record", real)

    recipient = _recipient(importing)

    assert _import(importing, _sealed(recipient)) == {"transfer_id": TRANSFER, "outcome": "imported"}
    assert _items(importing) == [ITEM]


# ---------------------------------------------------------------- step 4: the import


def test_a_permission_withdrawn_between_the_recipient_and_the_import_fails_it_and_shows_no_item(receiving):
    recipient = _recipient(receiving)
    (receiving / GOVERNANCE / "grants" / f"{PERMISSION}.yaml").unlink()
    _reload()

    answer = _import(receiving, _sealed(recipient))

    _failed(answer, "RELEASE_NO_PERMISSION", receiving)
    # The first outcome stands even when the permission comes back and the same bytes arrive again.
    _permit(receiving)
    assert _import(receiving, _sealed(recipient)) == answer
    assert _items(receiving) == []


@pytest.mark.parametrize("field, value", [
    ("transfer_id", OTHER_TRANSFER),
    ("source_workspace", ANOTHER_WORKSPACE),
    ("destination_workspace", ANOTHER_WORKSPACE),
    ("purpose", "another-purpose"),
])
def test_a_manifest_that_names_another_transfer_workspace_or_purpose_imports_nothing(receiving, field, value):
    recipient = _recipient(receiving)

    answer = _import(receiving, _sealed(recipient, **{field: value}))

    _failed(answer, "RELEASE_MANIFEST_MISMATCH", receiving)


def test_bytes_whose_digest_differs_from_the_manifest_import_nothing(receiving):
    recipient = _recipient(receiving)

    answer = _import(receiving, _sealed(recipient, content_sha256=hashlib.sha256(b"other bytes").hexdigest()))

    _failed(answer, "RELEASE_DIGEST_MISMATCH", receiving)


def test_a_release_that_another_key_sealed_imports_nothing(receiving):
    _recipient(receiving)
    stranger = subprocess.run(["age-keygen"], capture_output=True, check=True, text=True)
    other_recipient = next(line.rsplit(": ", 1)[1] for line in stranger.stderr.splitlines() if line.startswith("Public key"))

    answer = _import(receiving, _sealed(other_recipient))

    _failed(answer, "RELEASE_UNDECRYPTABLE", receiving)


def test_bytes_over_the_payload_cap_import_nothing(receiving):
    recipient = _recipient(receiving)

    answer = _import(receiving, _sealed(recipient, b"x" * (release_transfer.MAX_PAYLOAD_BYTES + 1)))

    _failed(answer, "RELEASE_TOO_LARGE", receiving)


def test_an_audience_that_cannot_read_the_scope_imports_nothing(receiving):
    _permit(receiving, audience=OUTSIDERS)
    recipient = _recipient(receiving)

    answer = _import(receiving, _sealed(recipient))

    _failed(answer, "RELEASE_AUDIENCE_CLOSED", receiving)


def test_a_scope_that_no_new_page_can_belong_to_alone_imports_nothing(receiving):
    _write(receiving / GOVERNANCE, "scopes/lessons.yaml",
           f'governance_version: 1\nid: {SCOPE}\npaths: ["**/archive-*"]\ndefault_deny: true\n')
    _reload()
    recipient = _recipient(receiving)

    answer = _import(receiving, _sealed(recipient))

    _failed(answer, "RELEASE_SCOPE_UNUSABLE", receiving)


def test_bytes_that_are_not_text_import_nothing(receiving):
    recipient = _recipient(receiving)

    answer = _import(receiving, _sealed(recipient, b"\xff\xfe not text"))

    _failed(answer, "RELEASE_NOT_TEXT", receiving)


@pytest.mark.timeout(SERVED_TIMEOUT)
def test_a_policy_that_cannot_compile_leaves_the_transfer_open_and_the_retry_imports(importing):
    recipient = _recipient(importing)
    ciphertext = _sealed(recipient)
    _write(importing / GOVERNANCE, "rules/lessons-partners.yaml",
           f'governance_version: 1\nid: {RULE}\nscope_ids: ["{SCOPE}"]\naudience: {PARTNERS}\nceiling: 9\n')
    _reload()

    with pytest.raises(release_transfer.ReleaseRefused) as refused:
        _import(importing, ciphertext)
    _write(importing / GOVERNANCE, "rules/lessons-partners.yaml",
           f'governance_version: 1\nid: {RULE}\nscope_ids: ["{SCOPE}"]\naudience: {PARTNERS}\nceiling: 3\n')
    _reload()

    assert (refused.value.code, refused.value.status, refused.value.retry_after) == ("RELEASE_POLICY_UNAVAILABLE", 503, 5)
    assert _import(importing, ciphertext) == {"transfer_id": TRANSFER, "outcome": "imported"}


def test_a_ciphertext_cap_covers_the_largest_manifest_and_payload_that_the_seal_can_make(receiving):
    # Each astral character spells as twelve bytes of ASCII JSON, and the destination and purpose each hold 256.
    widest = "\U0001f600" * 256
    recipient = _recipient(receiving)

    ciphertext = _sealed(
        recipient, b"x" * release_transfer.MAX_PAYLOAD_BYTES, destination_workspace=widest, purpose=widest)

    assert len(ciphertext) <= release_import.MAX_CIPHERTEXT_BYTES


# ---------------------------------------------------------------- step 4 again: retries, restarts and expiry


@pytest.mark.timeout(SERVED_TIMEOUT)
def test_a_retry_after_a_lost_answer_returns_the_first_outcome_and_writes_one_item(importing):
    recipient = _recipient(importing)
    ciphertext = _sealed(recipient)

    first = _import(importing, ciphertext)
    # A retry with other bytes, and one after the item was withdrawn, still answer the first outcome.
    changed = _import(importing, _sealed(recipient, b"Other bytes.\n"))
    remove_page(importing, ITEM)
    withdrawn = _import(importing, ciphertext)

    assert first == changed == withdrawn == {"transfer_id": TRANSFER, "outcome": "imported"}
    assert _items(importing) == []
    assert _held(importing) == [f"transfer-{TRANSFER}.json"]


@pytest.mark.timeout(SERVED_TIMEOUT)
@pytest.mark.parametrize("expired", [False, True], ids=["key-current", "key-expired"])
def test_a_cell_that_stopped_after_writing_the_item_records_it_as_imported_on_the_retry(importing, monkeypatch, expired):
    recipient = _recipient(importing)
    ciphertext = _sealed(recipient)
    real = release_import._close

    def lost(*arguments, **options):
        raise release_transfer.state_unreadable()

    monkeypatch.setattr(release_import, "_close", lost)
    with pytest.raises(release_transfer.ReleaseRefused):
        _import(importing, ciphertext)
    monkeypatch.setattr(release_import, "_close", real)
    written = page_bytes(importing, ITEM)
    # The permission is gone by the retry, but the page was admitted when it was written.
    (importing / GOVERNANCE / "grants" / f"{PERMISSION}.yaml").unlink()
    _reload()
    if expired:
        record = release_import.state_dir(importing) / f"transfer-{TRANSFER}.json"
        record.write_text(json.dumps({**json.loads(record.read_text()), "expires_at": 0}))

    answer = _import(importing, ciphertext)

    assert answer == {"transfer_id": TRANSFER, "outcome": "imported"}
    assert page_bytes(importing, ITEM) == written and _items(importing) == [ITEM]


@pytest.mark.timeout(SERVED_TIMEOUT)
def test_a_destination_that_restarted_between_the_recipient_and_the_import_still_imports(importing):
    recipient = _recipient(importing)
    # A restart loses every in-process cache; the key and the record are on disk.
    _reload()
    workspace_members._PARSED.clear()

    answer = _import(importing, _sealed(recipient))

    assert answer == {"transfer_id": TRANSFER, "outcome": "imported"}
    assert _items(importing) == [ITEM]


def test_a_transfer_that_no_ciphertext_reached_before_its_key_expired_is_recorded_as_failed(receiving, monkeypatch):
    recipient = _recipient(receiving)
    now = time.time
    monkeypatch.setattr(release_import.time, "time", lambda: now() + release_import.KEY_LIFETIME_SECONDS + 60)

    answer = _import(receiving, _sealed(recipient))

    _failed(answer, "RELEASE_EXPIRED", receiving)
    shown = _as_owner(release_import.status, receiving)
    assert shown["state"] == "failed" and "expired" in shown["reason"]


# ---------------------------------------------------------------- the routes bind the proof to the transfer, the source and the body


def test_a_proof_for_another_transfer_source_purpose_or_body_reaches_neither_destination_route(
    receiving, switched_cell, proof_key
):
    body = json.dumps({"purpose": PURPOSE}).encode()
    cases = {
        "another transfer": {"proves_transfer": OTHER_TRANSFER},
        "another source workspace": {"proves_workspace": ANOTHER_WORKSPACE},
        "another body": {"proves_body": b'{"purpose":"another-purpose"}'},
        "a release-transfer proof": None,
    }

    async def scenario(client):
        answers = {}
        for name, proves in cases.items():
            for route in (RECIPIENT_ROUTE, IMPORT_ROUTE):
                if proves is None:
                    headers = {cloud_origin.ORIGIN_HEADER: _proof(proof_key, {
                        **LOGIN, "target_sha256": _digest(TRANSFER.encode()), "request_sha256": _digest(body)},
                        version=1, purpose="release-transfer")}
                    answers[name, route] = await client.post(
                        route.format(TRANSFER), params={"source_workspace": TENANT}, content=body, headers=headers)
                else:
                    answers[name, route] = await _post(client, proof_key, route, body, **proves)
        return answers

    answers = _run(switched_cell, scenario)

    assert {key: answer.status_code for key, answer in answers.items()} == dict.fromkeys(answers, 401)
    assert {answer.json()["code"] for answer in answers.values()} == {"RELEASE_PROOF_REQUIRED"}
    assert _held(receiving) == []


def test_a_ciphertext_over_the_cap_is_refused_before_any_outcome_is_kept(receiving, switched_cell, proof_key):
    _recipient(receiving)
    oversize = b"\0" * (release_import.MAX_CIPHERTEXT_BYTES + 1)

    async def scenario(client):
        return await _post(client, proof_key, IMPORT_ROUTE, oversize)

    refused = _run(switched_cell, scenario)

    assert (refused.status_code, refused.json()["code"]) == (413, "RELEASE_BODY_TOO_LARGE")
    assert json.loads((release_import.state_dir(receiving) / f"transfer-{TRANSFER}.json").read_text())["state"] == "awaiting-import"


def test_an_import_for_a_transfer_that_asked_for_no_recipient_is_refused_and_keeps_nothing(receiving, switched_cell, proof_key):
    async def scenario(client):
        return await _post(client, proof_key, IMPORT_ROUTE, b"not a release")

    refused = _run(switched_cell, scenario)

    assert (refused.status_code, refused.json()["code"]) == (409, "RELEASE_NO_RECIPIENT")
    assert _held(receiving) == []


@pytest.mark.timeout(SERVED_TIMEOUT)
def test_the_import_principal_writes_into_its_permission_scope_and_into_no_other(importing):
    _write(importing / GOVERNANCE, "scopes/private.yaml",
           f'governance_version: 1\nid: {PRIVATE_SCOPE}\npaths: ["Notes/Private/**"]\ndefault_deny: true\n')
    _reload()
    page = f"---\n{memory_refs.ID_FIELD}: 00000000-0000-4000-8000-000000000401\n---\nA lesson.\n"
    permitted = importing / "Knowledge Base" / LESSONS / "lesson.md"
    private = importing / "Knowledge Base/Notes/Private/lesson.md"

    def write(target: Path) -> None:
        # A page write of a store-mode vault runs on the thread that serves its store.
        projector.store_thread_runner(importing)(lambda _writer: vault.batch_atomic_write(
            [vault.PlannedWrite(path=target, content=page, create_only=True)], vault_root=importing))

    with request_scope(release_import_principal(transfer_id=TRANSFER, scope_id=SCOPE)):
        write(permitted)
        with pytest.raises(ValueError, match="WRITE_REFUSED"):
            write(private)
    with request_scope(release_import_principal(transfer_id=TRANSFER, scope_id=PRIVATE_SCOPE)):
        with pytest.raises(ValueError, match="WRITE_REFUSED"):
            write(importing / "Knowledge Base" / LESSONS / "another.md")

    assert page_exists(importing, permitted.relative_to(importing).as_posix())
    assert not page_exists(importing, private.relative_to(importing).as_posix())
    assert not page_exists(importing, f"Knowledge Base/{LESSONS}/another.md")


def test_the_import_principal_is_not_local_administration_and_no_queued_save_replays_it(receiving):
    who = release_import_principal(transfer_id=TRANSFER, scope_id=SCOPE)

    assert not who.administrative_ingress
    # A queued save stores only an owner's principal for its replay, and only the local owner or the sender reads a receipt.
    assert write_intake.principal_record(who) is None
    with pytest.raises(write_intake.OpError, match="unavailable"):
        write_intake.read(receiving, principal=who)
