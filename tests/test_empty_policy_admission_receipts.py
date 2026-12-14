"""Under an empty policy, a full release of an ordinary path to an unrestricted principal writes no receipt row.

OpenSpec skip-admission-receipts-under-an-empty-policy. Every case runs on a store-mode vault whose collection
store routes paths, so the older whole-vault skip never applies and the rule is the only thing that drops a row.
The old behaviour is the same request with `_receipt_row_skipped` and `_unrestricted_full_release` patched to
False. `_receipt_ordinary_path` is never patched: `_page_local_path` also reads it, and patching it would change
which verdicts the catalogue publishes.
"""

from __future__ import annotations

import json
import sys
import warnings
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import PurePosixPath

import httpx
import pytest
from test_collection_store_writer import manifest_path
from test_managed_collections_migration import coordinator_url  # noqa: F401
from test_vault_store_migration import ALPHA, BETA, DIAGRAM, migrate_apply, vault  # noqa: F401
from test_vault_store_read_surface import READ_INVOCATIONS, answer, clear_reader_caches, comparable
from test_vault_store_readers import EXTERNAL, restrict_external

from evermatter import (
    context_fit,
    context_task,
    context_views,
    lexstore,
    relation_census,
    request_budget,
    schema,
    working_set_conversation,
)
from evermatter.collection_store import ownership, preview
from evermatter.governance import egress, raw_protection
from evermatter.governance import policy as policy_module
from evermatter.governance.decisions import Decision
from evermatter.governance.policy import DISCLOSURE_MAX, DISCLOSURE_MIN
from evermatter.governance.principal import OWNER_AUDIENCE, effective_principal, request_scope

#: The vault's ordinary paths: two Markdown pages and a binary, none RAW-marked, in a payload tree or in a layer.
ORDINARY = (ALPHA, BETA, DIAGRAM)
TURN = "What do we know about the lighthouse keeper and the tide table?"
#: One owner request per recorder family that the design names, through the registered command an MCP or REST
#: door dispatches. `activate_context` is the request this change targets.
REQUESTS = {
    "activate_context": {"turn": TURN, "max_chars": 8000},
    "ask_memory": {"query": "lighthouse tide", "rerank": False},
    "list_directory": {"path": "Knowledge Base/Notes", "recursive": True},
    "connect_memory:graph-context": {"operation": "graph-context", "path": ALPHA, "depth": 2},
    "schema_memory:census": {"operation": "census", "subject": "relations"},
}
PROVIDER = "fixture-provider"


@dataclass(frozen=True)
class Call:
    """One `_outcome_for_decision` call inside an emitting boundary, and whether it appended a row."""

    recorder: str
    path: str
    audience: str
    outcome: str
    level: int | None
    hashed: bool
    recorded: bool

    @property
    def owner_full_release(self) -> bool:
        return self.audience == OWNER_AUDIENCE and self.outcome == "released" and self.level == DISCLOSURE_MAX


@dataclass
class Run:
    calls: list[Call] = field(default_factory=list)
    #: `(path, bytes read)` for each read that `_receipt_bytes` made to hash a page for a receipt row.
    reads: list[tuple[str, int | None]] = field(default_factory=list)

    def ordinary(self) -> list[Call]:
        return [call for call in self.calls if call.path in ORDINARY]

    def ordinary_reads(self) -> list[tuple[str, int | None]]:
        return [read for read in self.reads if read[0] in ORDINARY]

    def decisions(self) -> set[tuple[str, str, str, str, int | None]]:
        return {(call.recorder, call.path, call.audience, call.outcome, call.level) for call in self.ordinary()}


class Recording:
    def __init__(self) -> None:
        self.run = Run()

    def restart(self) -> Run:
        self.run = Run()
        return self.run


@pytest.fixture
def recording(monkeypatch) -> Recording:
    """Wrap the receipt recorder and its page read; the product code under them runs unchanged."""
    record = Recording()
    decide = egress._outcome_for_decision
    receipt_bytes = egress._receipt_bytes

    def observed(vault_root, rel_path, **kwargs):
        collector = egress._collector()
        before = None if collector is None or collector.sink else len(collector.outcomes)
        decide(vault_root, rel_path, **kwargs)
        if before is not None:
            decision = kwargs["decision"]
            record.run.calls.append(Call(
                recorder=sys._getframe(1).f_code.co_qualname, path=rel_path, audience=kwargs["audience"],
                outcome=kwargs["outcome"], level=None if decision is None else decision.level,
                hashed=kwargs.get("content_hash") is not None, recorded=len(collector.outcomes) > before,
            ))

    def read(vault_root, rel_path):
        raw = receipt_bytes(vault_root, rel_path)
        record.run.reads.append((rel_path, None if raw is None else len(raw)))
        return raw

    monkeypatch.setattr(egress, "_outcome_for_decision", observed)
    monkeypatch.setattr(egress, "_receipt_bytes", read)
    return record


@pytest.fixture
def store_vault(vault, monkeypatch):  # noqa: F811
    """The migration fixture's vault in store mode, with an empty policy and no context-fit placement."""
    monkeypatch.delenv(context_fit.CONTEXT_FIT_ENV, raising=False)
    # The census dates its cohort; one date keeps two runs of it comparable.
    monkeypatch.setattr(relation_census, "_cohort_now", lambda: datetime(2026, 1, 1, tzinfo=UTC))
    assert lexstore.await_repairs_idle(vault)
    assert migrate_apply(vault) == 0
    assert policy_module.load(vault).empty
    # The collection store routes paths, so the whole-vault skip is off and the patched baseline is today's code.
    assert not ownership.routes_no_path(vault)
    assert not egress.caller_restricted(vault, principal=effective_principal())
    return vault


@contextmanager
def without_the_rule(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(egress, "_receipt_row_skipped", lambda *args, **kwargs: False)
        patch.setattr(egress, "_unrestricted_full_release", lambda *args, **kwargs: False)
        yield


def cold(root) -> None:
    clear_reader_caches(root)
    egress.clear_decision_memo()


def request(root, recording: Recording, sample: str) -> tuple[object, Run]:
    run = recording.restart()
    value = answer(READ_INVOCATIONS[sample], root, REQUESTS[sample], schema.load_source_schema(root))
    assert "refusal" not in value, value
    return comparable(value, graph_root=root), run


def sizes(root) -> dict[str, int]:
    return {path: len((root / path).read_bytes()) for path in ORDINARY}


@pytest.mark.parametrize("sample", list(REQUESTS))
def test_an_owner_request_neither_reads_nor_records_an_ordinary_full_release(store_vault, recording, monkeypatch, sample):
    """A cold and a warm owner request that rehash every ordinary page, or that change an answer or a verdict."""
    cold(store_vault)
    with without_the_rule(monkeypatch):
        baseline_answer, baseline = request(store_vault, recording, sample)
    cold(store_vault)
    rule_answer, rule = request(store_vault, recording, sample)
    warm_answer, warm = request(store_vault, recording, sample)

    assert rule_answer == baseline_answer
    assert warm_answer == baseline_answer
    assert rule.decisions() == baseline.decisions()
    for run in (rule, warm):
        assert [call for call in run.ordinary() if call.recorded and call.owner_full_release] == []
        assert run.ordinary_reads() == []
    # Today each ordinary path that a recorder without a hash records is read once, in full, to hash it.
    unhashed = {call.path for call in baseline.ordinary() if call.recorded and not call.hashed}
    read = {path for path, _ in baseline.ordinary_reads()}
    assert read == unhashed
    whole = sizes(store_vault)
    assert all(size == whole[path] for path, size in baseline.ordinary_reads())
    # Not vacuous: the baseline recorded an owner full release that `_receipt_bytes` hashed, so a baseline with no
    # such row fails here instead of passing the absence checks above.
    unhashed_rows = {call.path for call in baseline.ordinary()
                     if call.recorded and call.owner_full_release and not call.hashed}
    assert unhashed_rows and unhashed_rows <= read, f"{sample}: the baseline recorded no hashed owner full release"
    served = {path for path in ORDINARY if path in json.dumps(baseline_answer, default=str)}
    if sample == "activate_context":
        assert served & read, "the activation must read a page that it serves for its receipt today"
    reached = sorted({(call.recorder, call.hashed) for call in baseline.ordinary() if call.owner_full_release})
    warnings.warn(f"{sample} reached {reached}", stacklevel=1)


def decides_a_row(root, path, *, decision, outcome, principal) -> list[dict]:
    """The rows one direct decision appends in its own boundary. A hash is passed, so no page is read."""
    with egress.disclosure_boundary(root, "receipt_rule_probe") as collector:
        egress._outcome_for_decision(
            root, path, decision=decision, policy=policy_module.load(root),
            audience=OWNER_AUDIENCE if principal is None else principal.audience_id, outcome=outcome,
            principal=principal, content_hash="0" * 64, size=0,
        )
    return [outcome.value for outcome in collector.outcomes]


def test_a_row_that_a_rule_or_a_refusal_can_need_still_records(store_vault, recording, monkeypatch):
    """A layer, RAW, payload, bound-writer, restricted, unbound, withheld, authorized or unavailable row dropped."""
    owner = effective_principal()
    full = Decision(DISCLOSURE_MAX)
    layer = str(PurePosixPath(manifest_path("records")).parent / "Items" / "Original.md")
    assert ownership.relevant(layer)
    raw = f"Knowledge Base/Notes/{raw_protection.PREFIX}capture.md"
    payload = "Knowledge Base/Notes/bundle.asice.documents/member.md"
    kept = {
        "collection layer": (layer, full, "released", owner),
        "RAW-marked": (raw, full, "released", owner),
        "payload tree": (payload, full, "released", owner),
        "restricted principal": (ALPHA, full, "released", EXTERNAL),
        "no bound principal": (ALPHA, full, "released", None),
        "withheld": (ALPHA, Decision(DISCLOSURE_MIN), "withheld", owner),
        "release authorized": (ALPHA, full, "release_authorized", owner),
        "unavailable read": (ALPHA, None, "withheld", owner),
    }
    for name, (path, decision, outcome, principal) in kept.items():
        rows = decides_a_row(store_vault, path, decision=decision, outcome=outcome, principal=principal)
        with without_the_rule(monkeypatch):
            today = decides_a_row(store_vault, path, decision=decision, outcome=outcome, principal=principal)
        assert len(rows) == 1 and rows == today, name
    # A bound writer decides from its own operation; only its presence matters to the rule, so any object binds.
    with preview.offline_owner(store_vault, object(), production=False):
        assert len(decides_a_row(store_vault, BETA, decision=full, outcome="released", principal=owner)) == 1
    # The one row the rule drops, for contrast.
    assert decides_a_row(store_vault, BETA, decision=full, outcome="released", principal=owner) == []


@pytest.mark.parametrize("failure", [OSError("session store unreadable"), request_budget.ReadBudgetExhausted()],
                         ids=["os-error", "budget-exhausted"])
def test_a_failed_restriction_check_keeps_every_row_and_is_asked_once(store_vault, recording, monkeypatch, failure):
    """A failed check that drops rows, escapes the recorder, or is retried for every path."""
    owner = effective_principal()
    asked = []
    restricted = egress.caller_restricted

    # Only the memo passes `principal`; `emit_boundary_receipt` asks with none, and must keep working.
    def failing(vault_root, *, principal=None, purpose=None):
        if principal is not None:
            asked.append(principal)
            raise failure
        return restricted(vault_root, principal=principal, purpose=purpose)

    monkeypatch.setattr(egress, "caller_restricted", failing)
    paths = [f"Knowledge Base/Notes/page-{number}.md" for number in range(5)]
    with egress.disclosure_boundary(store_vault, "receipt_rule_probe") as collector:
        for path in paths:
            egress._outcome_for_decision(
                store_vault, path, decision=Decision(DISCLOSURE_MAX), policy=policy_module.load(store_vault),
                audience=owner.audience_id, outcome="released", principal=owner, content_hash="0" * 64, size=0,
            )
    assert [call.path for call in recording.run.calls if call.recorded] == paths
    assert asked == [owner]
    assert collector.restricted_by_principal == {owner: True}


def test_the_restriction_check_runs_once_per_principal(store_vault, recording, monkeypatch):
    """A restriction check, with its session read, repeated for every candidate path."""
    owner = effective_principal()
    asked = []
    restricted = egress.caller_restricted

    def counted(vault_root, *, principal=None, purpose=None):
        if principal is not None:
            asked.append(principal)
        return restricted(vault_root, principal=principal, purpose=purpose)

    monkeypatch.setattr(egress, "caller_restricted", counted)
    with egress.disclosure_boundary(store_vault, "receipt_rule_probe") as collector:
        for who in (owner, EXTERNAL):
            for number in range(10):
                # Distinct paths per principal: the dedup key holds no audience.
                egress._outcome_for_decision(
                    store_vault, f"Knowledge Base/Notes/{who.audience_id}-{number}.md",
                    decision=Decision(DISCLOSURE_MAX), policy=policy_module.load(store_vault),
                    audience=who.audience_id, outcome="released", principal=who, content_hash="0" * 64, size=0,
                )
    assert sorted(asked, key=lambda who: who.audience_id) == sorted([owner, EXTERNAL], key=lambda who: who.audience_id)
    assert collector.restricted_by_principal == {owner: False, EXTERNAL: True}
    recorded = {call.audience for call in recording.run.calls if call.recorded}
    assert recorded == {EXTERNAL.audience_id}


def test_a_request_that_only_skipped_rows_appends_no_receipt_and_survives_a_receipt_store_failure(
        store_vault, recording, monkeypatch):
    """An unrestricted owner's read of ordinary pages refused because the receipt store is down."""
    owner = effective_principal()

    def emits():
        with egress.disclosure_boundary(store_vault, "receipt_rule_probe") as collector:
            for path in ORDINARY:
                egress._outcome_for_decision(
                    store_vault, path, decision=Decision(DISCLOSURE_MAX), policy=policy_module.load(store_vault),
                    audience=owner.audience_id, outcome="released", principal=owner,
                )
            return egress.emit_boundary_receipt(collector)

    def down(*args, **kwargs):
        raise OSError("receipt store down")

    monkeypatch.setattr(egress.receipts, "append_event", down)
    assert emits() is False
    with without_the_rule(monkeypatch), pytest.raises(egress.ReceiptUnavailableError):
        emits()


def test_the_first_policy_file_brings_the_rows_back(store_vault):
    """A rule added to a vault that had none, whose next decision of an ordinary full release still drops its row."""
    owner = effective_principal()
    full = Decision(DISCLOSURE_MAX)
    assert decides_a_row(store_vault, BETA, decision=full, outcome="released", principal=owner) == []
    restrict_external(store_vault, 'tags: ["secret"]')
    assert not policy_module.load(store_vault).empty
    assert len(decides_a_row(store_vault, BETA, decision=full, outcome="released", principal=owner)) == 1


def test_a_read_view_the_empty_policy_does_not_serve_still_records_withheld_rows(store_vault, recording):
    """A content-floor refusal of an ordinary page that leaves no receipt row under an empty policy."""
    cold(store_vault)
    calls = []
    with request_scope(effective_principal().with_read_view("owner_memory")):
        for sample in ("activate_context", "list_directory"):
            run = recording.restart()
            answer(READ_INVOCATIONS[sample], store_vault, REQUESTS[sample], schema.load_source_schema(store_vault))
            calls += run.ordinary()
    withheld = {call.path for call in calls if call.outcome == "withheld"}
    assert withheld
    assert {call.path for call in calls if call.outcome == "withheld" and call.recorded} == withheld


def test_a_provider_decided_inside_an_owner_request_keeps_its_rows(store_vault, recording, monkeypatch):
    """A provider's full-release rows lost with the owner's, or its boundary receipt no longer appended."""
    placement = context_fit.Placement(
        placement="api", runtime="openai", endpoint="https://provider.invalid/v1",
        model="fixture-model", model_revision="fixture-model", runtime_version="fixture-api",
        timeout_seconds=5.0, max_input_chars=32000, max_output_tokens=1000, resource_allowance_gib=1.0,
        provider_audience=PROVIDER, disclosure_authorized=True,
    )
    pages = (ALPHA, BETA)

    def fit() -> tuple[Run, list[dict], bool]:
        cold(store_vault)
        run = recording.restart()
        with egress.disclosure_boundary(store_vault, "activate_context") as collector:
            caller = context_views.CallerView.current(store_vault)
            candidates = []
            for path in pages:
                source = context_task.project_source(store_vault, path, caller)
                assert source is not None
                candidates.append({"ref": path, "source_ref": path, "source_version": source.version})
            # The provider is down: the pool comes back unordered, after each page was decided for the provider.
            ordered, _ = context_fit.interpret(
                store_vault, caller=caller, candidates=candidates, turn=TURN,
                conversation=working_set_conversation.NONE, placement=placement,
                transport=httpx.MockTransport(lambda _request: httpx.Response(503)),
            )
            assert ordered == candidates
            appended = egress.emit_boundary_receipt(collector)
        return run, [outcome.value for outcome in collector.outcomes], appended

    with without_the_rule(monkeypatch):
        baseline, _, _ = fit()
    rule, rows, appended = fit()

    def provider_rows(run: Run) -> set[tuple[str, str, str, int | None]]:
        return {(call.recorder, call.path, call.outcome, call.level)
                for call in run.calls if call.audience == PROVIDER and call.path in pages and call.recorded}

    # Containment, not equality: a provider row that the owner's row hid through the dedup may now record.
    assert provider_rows(rule) >= provider_rows(baseline)
    assert provider_rows(rule)
    assert [call for call in rule.calls if call.path in pages and call.recorded and call.owner_full_release] == []
    assert appended and any(row.get("audience") == PROVIDER for row in rows)
    # The provider's own row reads each page, and may read one that the owner's row spared before.
    assert len([read for read in rule.reads if read[0] in pages]) >= len(
        [read for read in baseline.reads if read[0] in pages])
