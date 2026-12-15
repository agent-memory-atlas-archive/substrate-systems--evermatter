"""The read-engine contention drill (serve-search-reads-from-a-rust-core, D13).

A store-mode vault at the load target answers a mix of requests while background work contends for the
interpreter, once per read engine, with the two engines paired on one runner in A/B then B/A order. The drill
reports each stage's p50 and p95, how much of it each engine served, and the figures that bound what any other
engine can gain. It judges the 0.7 bound, prints a verdict line and asserts nothing about it: a miss is a
finding for the owner, never a failed job.

    EVERMATTER_READ_ENGINE_DRILL_REPORT   the report's path; the drill runs only when it is set
    EVERMATTER_READ_ENGINE_DRILL_ENGINES  the two engines, `python,oracle` by default
    EVERMATTER_READ_ENGINE_DRILL_REPEATS  pairs, 5 by default
    EVERMATTER_READ_ENGINE_DRILL_SECONDS  the measured window of one arm, 90 by default

The oracle engine replays a tape that one extra `python` run records first, on its own copy of the vault. A run is
INVALID, and the verdict neither meets nor misses the bar, when that recording captured no index operation of
activation or find, or when an oracle arm answered under 90% of those operations from the tape: the arms would then
run the same code. A stage serves a request when its reply is neither refused nor degraded (D13), read from the
reply's own fields; the report names each unserved reason and each arm's tape counts by stage.
The embedding and CLIP lanes stay off on hosted runners (no model), so the index stages measured here are the
lexical ones that activation and the carry run: the vector and CLIP seams are covered by the seam tests. The
activations enter through the MCP door, under the live MCP path's request budget, and the report's `conditions`
names that choice, the vault's size and the background load, each with its reason.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import pytest
from test_collection_store_migration import stop_writer
from test_managed_collections_migration import OPERATOR_SECRET, coordinator_url  # noqa: F401
from test_collection_store_s1_gate import _until
from test_records_contention_drill import views_settled
from test_served_write_load import Save, remember, save, warm_half
from test_vault_store_graph_readers import (
    CLAIM,
    EVIDENCE,
    GENERATED,
    KEEPER,
    KEEPER_PAGE,
    PAGES,
    RECALL_TURN,
    RIVAL,
    commit_linked,
    drill_subprocess_env,
    host_identity,
    linked_page,
    service_warm_up,
)
from test_vault_store_migration import vault  # noqa: F401
from test_vault_store_read_write import put, stored  # noqa: F401
from test_vault_store_readers import EXTERNAL, restrict_external
from test_vault_store_rederive import project
from test_vault_store_served import commit, store_thread

REPORT = os.environ.get("EVERMATTER_READ_ENGINE_DRILL_REPORT")
ENGINES = tuple(os.environ.get("EVERMATTER_READ_ENGINE_DRILL_ENGINES", "python,oracle").split(","))
REPEATS = int(os.environ.get("EVERMATTER_READ_ENGINE_DRILL_REPEATS", "5"))
SECONDS = float(os.environ.get("EVERMATTER_READ_ENGINE_DRILL_SECONDS", "90"))
#: The bar of D13: the second engine's p95 over the first's, as the median of the pairs.
BOUND = 0.7
SERVED_FLOOR = 0.95
MEMORY_CEILING = 1.1
STAGES = ("activation/owner", "activation/restricted", "find", "save")
#: The stages whose index operations the tape records and replays: a save acknowledges and reads no index.
INDEXED_STAGES = ("activation/owner", "activation/restricted", "find")
#: A run whose oracle arm answers less than this share of its index operations from the tape compares python with
#: python for the rest, so the verdict refuses it.
TAPE_HIT_FLOOR = 0.9
#: How long an arm waits, with no load yet, for both activations to serve before its window opens.
READY_SECONDS = 900.0
#: The engine operations whose time and served share the report names.
INDEX_OPERATIONS = (
    "admitted_frequencies", "admitted_rank", "carry_statistics", "select_chunks", "search", "best_chunks",
    "search_semantic_units", "clip_search_above_chance", "dense_reading", "related_band",
)
#: Every tenth generated page carries the tag that the restricted caller's policy withholds.
WITHHELD_EVERY = 10
TOMBSTONED = (10, 20, 30)
UPLOAD_THREADS = 2
#: How the probe reads page signatures in an arm: `aggregate` (the default) reads every row in one sqlite step,
#: `rows` calls the product's per-row cursor read, which convoys on the GIL under a busy thread.
SIGNATURE_READ_ENV = "EVERMATTER_DRILL_SIGNATURE_READ"
#: The arm's label when the drill profiles it; unset leaves the arm unprofiled.
PROFILE_ENV = "EVERMATTER_DRILL_PROFILE"
#: Where a profiled arm writes its py-spy recordings, and the py-spy binary; without the binary only the in-process
#: sampler runs.
PROFILE_DIR_ENV = "EVERMATTER_DRILL_PROFILE_DIR"
PYSPY_ENV = "EVERMATTER_DRILL_PYSPY"
#: Profiled pairs: the other pairs stay unprofiled, so the stage figures of those arms carry no sampling cost.
PROFILED_REPEATS = (1, 3)
#: The in-process sampler's period, in seconds.
SAMPLE_SECONDS = 0.005
LOG = logging.getLogger("read_engine_drill")


def percentile(values, pct):
    """Nearest-rank percentile (the repository's one definition) of unsorted values; None for no values."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(1, math.ceil(pct / 100.0 * len(ordered))) - 1]


# --------------------------------------------------------------------------------------------------------------- #
# Judging (pure, and tested below)
# --------------------------------------------------------------------------------------------------------------- #


def stage_p95(arm, stage):
    return percentile(arm["stages"].get(stage, {}).get("ms", []), 95)


def served_share(arm, stage):
    row = arm["stages"].get(stage)
    return None if not row or not row["requests"] else row["served"] / row["requests"]


def tape_totals(arm, stages=INDEXED_STAGES):
    """Tape outcomes (`recorded`, `hit`, `miss`) summed over the given stages of one arm. An arm without a tape sums to zero."""
    totals = defaultdict(int)
    for stage, operations in ((arm or {}).get("tape", {}).get("by_stage", {})).items():
        if stage in stages:
            for outcomes in operations.values():
                for outcome, number in outcomes.items():
                    totals[outcome] += number
    return totals


def tape_problems(arms, record, *, repeats):
    """Why a run cannot be judged: its tape never carried the load it is meant to bound. Empty for a valid run.

    The oracle's gain bound is the python run against a run that replays python's own answers. If the recording
    captured nothing, or an oracle arm answered under 90% of its index operations from the tape, the arms ran the
    same code and their ratio says nothing, so the verdict is neither MET nor MISSED.
    """
    problems, figures = [], {"record_captured": None, "oracle": {}}
    captured = tape_totals(record)["recorded"] if record else 0
    figures["record_captured"] = captured
    if captured == 0:
        problems.append("the record arm captured no index operation of activation or find")
    for repeat in range(repeats):
        arm = arms.get((repeat, "oracle"))
        if arm is None:
            continue
        totals = tape_totals(arm)
        hit, miss = totals["hit"], totals["miss"]
        figures["oracle"][str(repeat)] = {"hit": hit, "miss": miss}
        if hit + miss == 0 or hit / (hit + miss) < TAPE_HIT_FLOOR:
            problems.append(
                f"oracle arm {repeat} answered {hit} of {hit + miss} index operations of activation and find from the "
                f"tape (floor {TAPE_HIT_FLOOR:.0%})"
            )
    return problems, figures


def verdict(arms, first, second, *, repeats, record=None):
    """The bar of D13 for two engines: the median of the pairs, each figure computed from the arms alone.

    `arms` maps `(repeat, engine)` to the arm's report; `record` is the recording arm's report when `oracle` runs.
    A figure that cannot be computed is None and fails the bar that needs it: an unknown is never a pass. A run
    whose tape did not carry the load is INVALID, which the bar does not judge.
    """
    figures = {"engines": [first, second], "repeats": repeats, "pairs": []}
    problems, figures["tape"] = tape_problems(arms, record, repeats=repeats) if "oracle" in (first, second) else ([], {})
    figures["invalid"] = problems
    ratios, memory = [], []
    for repeat in range(repeats):
        a, b = arms.get((repeat, first)), arms.get((repeat, second))
        if a is None or b is None:
            figures["pairs"].append(None)
            continue
        pair = {"repeat": repeat}
        for stage in ("activation/owner", "activation/restricted", "find"):
            base, other = stage_p95(a, stage), stage_p95(b, stage)
            pair[stage] = None if not base or other is None else other / base
        ratios.append(pair)
        if a.get("peak_rss_mb") and b.get("peak_rss_mb"):
            memory.append(b["peak_rss_mb"] / a["peak_rss_mb"])
        figures["pairs"].append(pair)
    figures["median_p95_ratio"] = {
        stage: (statistics.median(r[stage] for r in ratios) if ratios and all(r[stage] is not None for r in ratios) else None)
        for stage in ("activation/owner", "activation/restricted", "find")
    }
    slowest_second = {stage: max((stage_p95(arms[(r, second)], stage) or 0 for r in range(repeats) if (r, second) in arms), default=None)
                      for stage in ("activation/owner", "find")}
    fastest_first = {stage: min((stage_p95(arms[(r, first)], stage) for r in range(repeats)
                                 if (r, first) in arms and stage_p95(arms[(r, first)], stage)), default=None)
                     for stage in ("activation/owner", "find")}
    figures["slowest_second_beats_fastest_first"] = {
        stage: None if slowest_second[stage] is None or fastest_first[stage] is None
        else slowest_second[stage] < fastest_first[stage]
        for stage in slowest_second
    }
    shares = {}
    for stage in STAGES:
        found = [served_share(arms[(r, second)], stage) for r in range(repeats) if (r, second) in arms]
        shares[stage] = None if not found or any(share is None for share in found) else statistics.median(found)
    figures["second_served_share"] = shares
    figures["median_memory_ratio"] = statistics.median(memory) if memory else None
    figures["leaked_withheld_paths"] = sum(arm.get("leaked_withheld_paths", 0) for arm in arms.values())
    checks = {
        # A pair that did not run, or has an unmeasured figure, leaves the median to the pairs that did: unknown fails.
        "every_pair_measured": len(ratios) == repeats and all(
            pair is not None and all(pair[stage] is not None for stage in ("activation/owner", "activation/restricted", "find"))
            for pair in figures["pairs"]
        ),
        "activation_p95_within_bound": figures["median_p95_ratio"]["activation/owner"] is not None
        and figures["median_p95_ratio"]["activation/owner"] <= BOUND,
        "find_p95_within_bound": figures["median_p95_ratio"]["find"] is not None
        and figures["median_p95_ratio"]["find"] <= BOUND,
        "slowest_second_beats_fastest_first": all(v is True for v in figures["slowest_second_beats_fastest_first"].values()),
        "served_share": all(share is not None and share >= SERVED_FLOOR for share in shares.values()),
        "memory": figures["median_memory_ratio"] is not None and figures["median_memory_ratio"] <= MEMORY_CEILING,
        "no_withheld_path_released": figures["leaked_withheld_paths"] == 0,
    }
    figures["checks"] = checks
    figures["state"] = "INVALID" if problems else "MET" if all(checks.values()) else "MISSED"
    figures["met"] = figures["state"] == "MET"
    owner = figures["median_p95_ratio"]["activation/owner"]
    tape = figures["tape"]
    tape_line = "" if not tape else (
        f"; tape: record captured {tape['record_captured']}, oracle hit/miss "
        + (", ".join(f"{repeat}={n['hit']}/{n['miss']}" for repeat, n in tape["oracle"].items()) or "none")
    )
    if problems:
        figures["line"] = (
            f"READ ENGINE DRILL INVALID, not judged: {'; '.join(problems)}{tape_line}"
        )
    else:
        figures["line"] = (
            f"READ ENGINE DRILL {figures['state']} the bar: {second}/{first} activation p95 "
            f"{'unknown' if owner is None else f'{owner:.2f}'}x (bound {BOUND}x), "
            + ", ".join(f"{name}={'ok' if ok else 'MISS'}" for name, ok in checks.items()) + tape_line
        )
    return figures


def tape_fixture(**outcomes):
    """An arm's tape: `outcomes` (`recorded`, `hit`, `miss`) counted on one operation of the activation stage."""
    return {"by_stage": {"activation/owner": {"carry_statistics": outcomes}}}


def arm_fixture(ms_by_stage, *, served=None, rss=100.0, leaked=0, tape=None):
    return {
        "stages": {stage: {"ms": list(values), "requests": len(values), "served": len(values) if served is None else served}
                   for stage, values in ms_by_stage.items()},
        "peak_rss_mb": rss, "leaked_withheld_paths": leaked, "tape": tape if tape is not None else tape_fixture(hit=20),
    }


RECORD = {"tape": tape_fixture(recorded=20)}


def paired(first_ms, second_ms, **second):
    stages = ("activation/owner", "activation/restricted", "find", "save")
    return {
        (repeat, name): arm_fixture({stage: ms for stage in stages}, **extra)
        for repeat in range(3)
        for name, ms, extra in (("python", first_ms, {}), ("oracle", second_ms, second))
    }


def test_the_bar_is_met_only_when_every_figure_is_known_and_inside_it():
    met = verdict(paired([100] * 20, [60] * 20), "python", "oracle", repeats=3, record=RECORD)
    assert met["met"], met["line"]
    assert "MET the bar" in met["line"]
    assert not verdict(paired([100] * 20, [90] * 20), "python", "oracle", repeats=3, record=RECORD)["met"]
    # A degraded stage is not served, so degrading cannot meet the bar.
    assert not verdict(paired([100] * 20, [10] * 20, served=1), "python", "oracle", repeats=3, record=RECORD)["checks"]["served_share"]
    assert not verdict(paired([100] * 20, [60] * 20, rss=130.0), "python", "oracle", repeats=3, record=RECORD)["checks"]["memory"]
    assert not verdict(paired([100] * 20, [60] * 20, leaked=1), "python", "oracle", repeats=3, record=RECORD)["checks"]["no_withheld_path_released"]
    # A missing pair is unknown, and unknown fails.
    missing = paired([100] * 20, [60] * 20)
    del missing[(2, "oracle")]
    assert not verdict(missing, "python", "oracle", repeats=3, record=RECORD)["met"]


def test_the_slowest_repeat_of_the_second_engine_must_beat_the_fastest_of_the_first():
    arms = paired([100] * 20, [60] * 20)
    arms[(1, "oracle")] = arm_fixture({stage: [200] * 20 for stage in STAGES})  # one slow repeat, the median holds
    figures = verdict(arms, "python", "oracle", repeats=3, record=RECORD)
    assert figures["median_p95_ratio"]["activation/owner"] == pytest.approx(0.6)
    assert not figures["checks"]["slowest_second_beats_fastest_first"]


def test_a_stage_serves_only_a_reply_that_is_neither_refused_nor_degraded():
    ready = {"abstained": False, "map": {"state": "ready"}, "turn_slice": {"state": "ready"}}
    assert activation_outcome(ready) is None
    assert activation_outcome({"abstained": True, "abstention": {"reason": "index_warming"}}) == "abstained:index_warming"
    assert activation_outcome({**ready, "turn_slice": {"state": "skipped"}}) == "turn_slice:skipped"
    assert activation_outcome({**ready, "request_budget": {"applied": True}}) == "budget_limited"
    assert find_outcome(["hit"], [], [], []) is None
    assert find_outcome([], [], [], []) == "empty"
    assert find_outcome(["hit"], ["embeddings"], [], []) == "degraded:embeddings"


def test_a_run_whose_tape_did_not_carry_the_load_is_invalid_and_never_judged():
    fast = paired([100] * 20, [60] * 20)
    # Nothing recorded: every later figure compares python with python, so even a fast ratio is not a verdict.
    empty = verdict(fast, "python", "oracle", repeats=3, record={"tape": tape_fixture()})
    assert empty["state"] == "INVALID" and not empty["met"]
    assert empty["line"].startswith("READ ENGINE DRILL INVALID") and "captured no index operation" in empty["line"]
    assert verdict(fast, "python", "oracle", repeats=3)["state"] == "INVALID"  # no recording arm at all
    # An oracle arm that answered 80% from the tape is invalid, 90% is not, and an arm that asked nothing is invalid.
    for tape, state in ((tape_fixture(hit=9, miss=1), "MET"), (tape_fixture(hit=8, miss=2), "INVALID"), (tape_fixture(), "INVALID")):
        arms = paired([100] * 20, [60] * 20)
        arms[(1, "oracle")] = arm_fixture({stage: [60] * 20 for stage in STAGES}, tape=tape)
        figures = verdict(arms, "python", "oracle", repeats=3, record=RECORD)
        assert figures["state"] == state, figures["line"]
    # The counts are in the verdict line, and an engine pair without the oracle needs no tape.
    assert "oracle hit/miss 0=20/0, 1=0/0, 2=20/0" in figures["line"] and "record captured 20" in figures["line"]
    assert verdict(paired([100] * 20, [60] * 20), "python", "python", repeats=3)["state"] != "INVALID"


# --------------------------------------------------------------------------------------------------------------- #
# The vault
# --------------------------------------------------------------------------------------------------------------- #


def withheld_paths(pages):
    return {linked_page(index, pages=pages)[0] for index in range(0, pages, WITHHELD_EVERY)}


def prepare_seed(root, pages, links):
    """The generated vault in store mode: a hub, tombstoned pages and a policy that withholds one tag."""
    from evermatter.collection_store import connection
    from evermatter.collection_store.writer import CollectionWriter
    from evermatter.governance import lifecycle
    from evermatter.vault_store import derivation, write

    stop_writer()
    with connection.open_writer(connection.store_path(root), lease_check=lambda: True) as handle:
        writer = CollectionWriter(root, handle)
        for rel in (CLAIM, EVIDENCE, RIVAL):
            write.commit(writer, put(rel, PAGES[rel].encode()))
        write.commit(writer, put(KEEPER, KEEPER_PAGE))
        commit_linked(writer, pages, hub_links=links, link_cycle_pages=pages)
        project(writer, root)
        derivation.drain(root, writer)
    restrict_external(root, 'tags: ["cohort-0"]')
    # A governed page that is deleted leaves a tombstone, which takes the owner off the catalogue's own ranking and
    # onto the admitted branch that an engine serves.
    for index in TOMBSTONED:
        lifecycle.begin_deletion(
            root, source_rel=linked_page(index, pages=pages)[0], trash_rel=f"Knowledge Base/_trash/drill-{index}.md",
        )
    return {index: linked_page(index, pages=pages)[0] for index in TOMBSTONED}


# --------------------------------------------------------------------------------------------------------------- #
# One arm: runs in its own interpreter, as a serving process
# --------------------------------------------------------------------------------------------------------------- #


def response_paths(value):
    """Every string under a `path` key of a reply, which is what a caller may be shown."""
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "path" and isinstance(item, str):
                found.append(item)
            else:
                found.extend(response_paths(item))
    elif isinstance(value, (list, tuple)):
        for item in value:
            found.extend(response_paths(item))
    return found


def activation_outcome(packet):
    """None when the activation served, else the reason it did not, read from the reply's own fields.

    A served activation (D13) is neither refused (`abstained`, named by `abstention.reason`) nor degraded: each lane
    that the drill reads is `ready`, and the reply carries no `request_budget` block, which appears only when the
    request budget skipped or truncated a stage.
    """
    if not isinstance(packet, dict):
        return "no_packet"
    if packet.get("abstained") is not False:
        abstention = packet.get("abstention") if isinstance(packet.get("abstention"), dict) else {}
        reason = "abstained:" + str(abstention.get("reason"))
        # A warming answer names what it waits on, so the report says which warm state the load re-armed.
        diagnostics = abstention.get("diagnostics")
        waiting_on = diagnostics.get("waiting_on") if isinstance(diagnostics, dict) else None
        return reason if waiting_on is None else f"{reason}:{waiting_on}"
    for lane in ("map", "turn_slice"):
        state = (packet.get(lane) or {}).get("state")
        if state != "ready":
            return f"{lane}:{state}"
    if "request_budget" in packet:
        return "budget_limited"
    return None


def find_outcome(hits, degraded, failed, partial):
    """None when the find served: it found pages, and no lane was skipped, failed or cut short (D13)."""
    for name, lanes in (("degraded", degraded), ("failed", failed), ("partial", partial)):
        if lanes:
            return f"{name}:{','.join(sorted(map(str, lanes)))}"
    return None if hits else "empty"


def activation(root, restricted):
    """One activation turn through the MCP door, as the owner or as the restricted external caller.

    The MCP request context binds the request budget that the live MCP path runs under, as the save stage's does.
    Without it the dispatcher binds the REST and CLI doors' short activation budget
    (`request_budget.ACTIVATION_DOOR_BUDGET_SECONDS`), which under this load ends the turn before the slice's
    compile reaches the index stages: the drill would then time the map alone.
    """
    import contextlib
    import uuid

    from evermatter import command_surface, commands, writer_lease
    from evermatter.governance.principal import library_scope, request_scope

    command = next(command for command in commands.COMMANDS if command.name == "activate_context")
    arguments = {"turn": RECALL_TURN, "max_chars": 8000}
    with (
        library_scope(),
        request_scope(EXTERNAL) if restricted else contextlib.nullcontext(),
        command_surface.mcp_request_context(str(uuid.uuid4()), tool=command.name, arguments=arguments),
    ):
        packet = writer_lease.invoke_command(command, root, **arguments)
    # A lane that did not run is a stage that did not serve: the drill never counts an abstention as an answer.
    return activation_outcome(packet), packet


def keyword_find(root):
    from evermatter import find

    degraded, failed, partial = [], [], []
    hits = find.find(
        root, query="lantern lighthouse", mode="keyword", scope="kb-only", limit=15,
        degraded_out=degraded, failed_out=failed, partial_coverage_out=partial,
    )
    return find_outcome(hits, degraded, failed, partial), hits


def await_served_activations(root, seconds=READY_SECONDS):
    """Retry each activation, with no load yet, until it serves, and report what it waited on.

    A managed service builds its private-identity inventory and its activation index in the background. Until
    they finish, every activation abstains with `index_warming` after a wait of about a second and reads no index,
    so a window that opens before then measures no engine. The report says whether both callers served in time.
    """
    began = time.monotonic()
    waited_on, attempts = {}, 0
    ready = True
    for restricted in (False, True):
        caller = "restricted" if restricted else "owner"
        while True:
            attempts += 1
            try:
                outcome, _packet = activation(root, restricted)
            except Exception as failure:  # noqa: BLE001 - a failing activation is a reason to wait, then to report
                outcome = "error:" + type(failure).__name__
            if outcome is None:
                break
            waited_on[caller] = outcome
            if time.monotonic() - began > seconds:
                ready = False
                break
            time.sleep(2.0)
    return {"ready": ready, "seconds": time.monotonic() - began, "attempts": attempts, "waited_on": waited_on}


class Timings:
    """Durations by name, kept per thread-safe append."""

    def __init__(self):
        self.lock = threading.Lock()
        self.values = defaultdict(list)
        #: The calling thread's CPU time of each duration in `values`, in the same order: wall minus CPU is waiting.
        self.cpu = defaultdict(list)
        #: The same durations by the stage of the thread that spent them, so a report can give a stage's share.
        self.staged = defaultdict(lambda: defaultdict(float))
        #: Tape outcomes (`recorded`, `hit`, `miss`) by stage and operation: what the replay answered, per request kind.
        self.tape = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))

    def add(self, name, milliseconds, cpu_milliseconds=None):
        with self.lock:
            self.values[name].append(milliseconds)
            if cpu_milliseconds is not None:
                self.cpu[name].append(cpu_milliseconds)
            self.staged[name][getattr(THREAD, "stage", "background")] += milliseconds

    def count_tape(self, operation, outcome):
        # One foreground thread serves each stage, so the calling thread's stage names whose request asked.
        with self.lock:
            self.tape[getattr(THREAD, "stage", "background")][operation][outcome] += 1

    def wrap(self, name, function):
        def timed(*args, **kwargs):
            started, cpu = time.perf_counter(), time.thread_time()
            try:
                return function(*args, **kwargs)
            finally:
                self.add(name, (time.perf_counter() - started) * 1000, (time.thread_time() - cpu) * 1000)

        return timed


#: The stage that the current thread serves; a thread that serves none is background load.
THREAD = threading.local()


class TimedEngine:
    """The engine of a vault with each index operation timed. Everything else passes through."""

    def __init__(self, engine, timings):
        self._engine, self._timings = engine, timings
        if hasattr(engine, "count") and not getattr(engine, "counted_by_drill", False):
            # A taped engine counts each operation's outcome in its own `count`; the drill keeps the stage with it.
            engine.counted_by_drill, counted = True, engine.count

            def count(operation, outcome):
                timings.count_tape(operation, outcome)
                counted(operation, outcome)

            engine.count = count

    def __getattr__(self, name):
        attribute = getattr(self._engine, name)
        return self._timings.wrap("index." + name, attribute) if name in INDEX_OPERATIONS else attribute


class AdmissionProbe:
    """Which route each admitted-set build takes, what it decides live and receipts, and what its row fills cost.

    The design of a cross-request admission reuse needs these before it picks a mechanism: whether the build serves
    from the caller's page cut, from published verdicts or decides every candidate live, and whether its time is
    decisions or waits on another request's row fill. Every patch calls through to the function it replaces with the
    same arguments, so the build decides, receipts and caches as it does unpatched. Counters attribute to the calling
    thread: a decision that the collection store answers on its own thread shows as the caller's wall, not its CPU.
    """

    def __init__(self, check_signatures=False):
        self.lock = threading.Lock()
        self.local = threading.local()
        #: One row per admitted-set build, in the order they finished.
        self.calls = []
        #: Row fill time by (stage, whether inside a build, function): calls, fills, wall and thread CPU.
        self.fills = defaultdict(lambda: {"calls": 0, "filled": 0, "wall_ms": 0.0, "cpu_ms": 0.0})
        #: `_bounded_fill` by (stage, whether inside a build, the function that holds it): wait and hold, wall and CPU.
        self.waits = defaultdict(lambda: {
            "entries": 0, "deadlines": 0, "wait_ms": 0.0, "wait_cpu_ms": 0.0, "hold_ms": 0.0, "hold_cpu_ms": 0.0,
        })
        #: Wall and thread CPU of the published-verdict path by (stage, whether inside a build, function); nested spans
        #: are inside their callers' figures (`_published_plan` holds `_generation_signatures` holds `_page_signatures`).
        self.spans = defaultdict(lambda: {"calls": 0, "wall_ms": 0.0, "cpu_ms": 0.0, "rows": 0})
        #: Each `_page_signatures` call by stage: wall, thread CPU and rows returned.
        self.signature_calls = defaultdict(list)
        self.signature_read = os.environ.get(SIGNATURE_READ_ENV, "aggregate")
        #: The `aggregate` variant's first call compares its dict with the product read's on the same connection. It
        #: costs two per-row reads inside one request, so only the unmeasured record arm runs it.
        self.check_signatures = check_signatures
        self.signature_check = None
        self.restore = []

    def _call(self):
        return getattr(self.local, "call", None)

    def _stack(self):
        stack = getattr(self.local, "stack", None)
        if stack is None:
            stack = self.local.stack = []
        return stack

    def _patch(self, owner, name, replacement):
        self.restore.append((owner, name, owner.__dict__[name] if isinstance(owner, type) else getattr(owner, name)))
        setattr(owner, name, replacement)

    def install(self):
        import contextlib
        import functools

        from evermatter import lexstore, published_admission
        from evermatter.governance import egress

        probe = self
        store = lexstore.LexicalStore

        def count(key, wall=None, cpu=None):
            row = probe._call()
            if row is not None:
                row[key] = row.get(key, 0) + 1
                if wall is not None:
                    row[key + "_ms"] = row.get(key + "_ms", 0.0) + wall
                    row[key + "_cpu_ms"] = row.get(key + "_cpu_ms", 0.0) + cpu

        admitted = store._request_admitted_paths

        def request_admitted_paths(self, conn, context, scope="kb"):
            from evermatter.collection_store.preview import bound_writer

            row = {"stage": getattr(THREAD, "stage", "background"), "scope": scope,
                   "visible": type(context.visible).__name__, "caller_release": bool(context.caller_release),
                   "route": None, "candidates": None}
            outer, probe.local.call = probe._call(), row
            started, cpu = time.perf_counter(), time.thread_time()
            failed = None
            try:
                return admitted(self, conn, context, scope)
            except BaseException as failure:
                failed = failure
                raise
            finally:
                row["wall_ms"] = (time.perf_counter() - started) * 1000
                row["cpu_ms"] = (time.thread_time() - cpu) * 1000
                probe.local.call = outer
                row["route"] = ("raised:" + type(failed).__name__ if failed is not None
                                else "A_page_cut" if row.get("cut")
                                else "B_published" if row.get("published_plan")
                                else "C_live" if row.get("live_loop")
                                else "reused_within_request")
                writer = bound_writer(self.vault_root)
                row["writer_bound"] = writer is not None
                row["writer_operation"] = None if writer is None else getattr(writer, "_operation", None) is not None
                if context.generation is not None:
                    # The snapshot part of the build's key: equal digests on consecutive builds mean no revision moved.
                    row["snapshot"] = hashlib.blake2b(repr(context.generation[4:]).encode(), digest_size=6).hexdigest()
                if failed is None:
                    # After the build, outside its timing: the basis that decides whether the store cut may serve.
                    began = time.perf_counter()
                    try:
                        basis = egress.release_basis(self.vault_root, purpose=context.release_purpose)
                        row["release_basis"] = {"withheld": basis.withheld, "filtering": basis.filtering}
                    except (Exception, request_budget_exhausted()) as failure:  # noqa: BLE001 - the probe never fails a request
                        row["release_basis"] = {"error": type(failure).__name__}
                    row["release_basis_probe_ms"] = (time.perf_counter() - began) * 1000
                with probe.lock:
                    probe.calls.append(row)

        released_cut = lexstore._released_cut

        def _released_cut(*args, **kwargs):
            started, cpu = time.perf_counter(), time.thread_time()
            try:
                cut = released_cut(*args, **kwargs)
            finally:
                record_span("_released_cut", started, cpu)
            row = probe._call()
            if row is not None:
                row["cut"] = row.get("cut", False) or cut is not None
            return cut

        deciding = lexstore.deciding

        @contextlib.contextmanager
        def probed_deciding(*args, **kwargs):
            row = probe._call()
            live = row is not None and not getattr(probe.local, "publishing", False)
            if live:
                row["live_loop"] = True
                probe.local.loop, started, cpu = True, time.perf_counter(), time.thread_time()
            try:
                with deciding(*args, **kwargs) as scope:
                    yield scope
            finally:
                if live:
                    probe.local.loop = False
                    row["live_loop_ms"] = row.get("live_loop_ms", 0.0) + (time.perf_counter() - started) * 1000
                    row["live_loop_cpu_ms"] = row.get("live_loop_cpu_ms", 0.0) + (time.thread_time() - cpu) * 1000

        published_plan = store._published_plan

        def _published_plan(self, *args, **kwargs):
            started, cpu = time.perf_counter(), time.thread_time()
            try:
                plan = published_plan(self, *args, **kwargs)
            finally:
                record_span("_published_plan", started, cpu)
            row = probe._call()
            if row is not None:
                row["published_plan"] = True
                row["published_missing"] = len(plan.missing)
            return plan

        publish_verdicts = store._publish_verdicts

        def _publish_verdicts(self, *args, **kwargs):
            probe.local.publishing = True
            started, cpu = time.perf_counter(), time.thread_time()
            try:
                return publish_verdicts(self, *args, **kwargs)
            finally:
                probe.local.publishing = False
                record_span("_publish_verdicts", started, cpu)

        def filling(name, original):
            def filled(self, *args, **kwargs):
                frame = {"name": name, "filled": False}
                stack = probe._stack()
                stack.append(frame)
                started, cpu = time.perf_counter(), time.thread_time()
                try:
                    result = original(self, *args, **kwargs)
                    if name == "_snapshot_recall_rows":
                        row = probe._call()
                        if row is not None:
                            row["candidates"] = len(result.carry_candidates)
                            row["outside_carry"] = len(result.outside_carry)
                    return result
                finally:
                    stack.pop()
                    wall, used = (time.perf_counter() - started) * 1000, (time.thread_time() - cpu) * 1000
                    inside = probe._call() is not None
                    count(name, wall, used)
                    with probe.lock:
                        entry = probe.fills[(getattr(THREAD, "stage", "background"), inside, name)]
                        entry["calls"] += 1
                        entry["filled"] += frame["filled"]
                        entry["wall_ms"] += wall
                        entry["cpu_ms"] += used

            return filled

        bounded_fill = lexstore._bounded_fill

        @contextlib.contextmanager
        def _bounded_fill(fill, conn):
            stack = probe._stack()
            holder = stack[-1]["name"] if stack else "other"
            if stack:
                stack[-1]["filled"] = True
            key = (getattr(THREAD, "stage", "background"), probe._call() is not None, holder)
            started, cpu = time.perf_counter(), time.thread_time()
            entered = False
            try:
                with bounded_fill(fill, conn):
                    entered = True
                    held, held_cpu = time.perf_counter(), time.thread_time()
                    try:
                        yield
                    finally:
                        ended, ended_cpu = time.perf_counter(), time.thread_time()
                        with probe.lock:
                            entry = probe.waits[key]
                            entry["entries"] += 1
                            entry["wait_ms"] += (held - started) * 1000
                            entry["wait_cpu_ms"] += (held_cpu - cpu) * 1000
                            entry["hold_ms"] += (ended - held) * 1000
                            entry["hold_cpu_ms"] += (ended_cpu - held_cpu) * 1000
                        count("fill_wait", (held - started) * 1000, (held_cpu - cpu) * 1000)
            finally:
                if not entered:
                    # The wait stopped at the request's deadline (or failed) before the fill was held.
                    with probe.lock:
                        entry = probe.waits[key]
                        entry["deadlines"] += 1
                        entry["wait_ms"] += (time.perf_counter() - started) * 1000
                        entry["wait_cpu_ms"] += (time.thread_time() - cpu) * 1000

        def counting(name, original):
            @functools.wraps(original)
            def counted(*args, **kwargs):
                row = probe._call()
                if row is None:
                    return original(*args, **kwargs)
                depth = getattr(probe.local, name, 0)
                setattr(probe.local, name, depth + 1)
                started, cpu = time.perf_counter(), time.thread_time()
                try:
                    return original(*args, **kwargs)
                finally:
                    setattr(probe.local, name, depth)
                    if depth == 0:
                        count(name, (time.perf_counter() - started) * 1000, (time.thread_time() - cpu) * 1000)
                    else:
                        count(name + "_nested")

            return counted

        def visible_counter(original):
            def __call__(self, path):
                row = probe._call()
                if row is not None:
                    row["visible_calls"] = row.get("visible_calls", 0) + 1
                    if getattr(probe.local, "loop", False):
                        row["visible_calls_in_live_loop"] = row.get("visible_calls_in_live_loop", 0) + 1
                return original(self, path)

            return __call__

        def record_span(name, started, cpu, rows=None):
            wall, used = (time.perf_counter() - started) * 1000, (time.thread_time() - cpu) * 1000
            stage, inside = getattr(THREAD, "stage", "background"), probe._call() is not None
            count(name, wall, used)
            with probe.lock:
                entry = probe.spans[(stage, inside, name)]
                entry["calls"] += 1
                entry["wall_ms"] += wall
                entry["cpu_ms"] += used
                if rows is not None:
                    entry["rows"] += rows
                    probe.signature_calls[stage].append(
                        {"inside_build": inside, "wall_ms": wall, "cpu_ms": used, "rows": rows}
                    )
            if rows is not None:
                row = probe._call()
                if row is not None:
                    row["_page_signatures_rows"] = row.get("_page_signatures_rows", 0) + rows

        def spanned(name, original):
            def timed(*args, **kwargs):
                started, cpu = time.perf_counter(), time.thread_time()
                try:
                    return original(*args, **kwargs)
                finally:
                    record_span(name, started, cpu)

            return timed

        rows_read = store.__dict__["_page_signatures"].__func__

        def aggregate_read(conn, col):
            # One sqlite step returns every row, so the GIL is released and reacquired once rather than once per row.
            (payload,) = conn.execute(
                "SELECT json_group_array(json_array(path, content_hash, mtime_ns)) "
                f"FROM {lexstore.lexical_source(conn, 'pages')} WHERE {col} = 1 AND content_hash IS NOT NULL"
            ).fetchone()
            return {sys.intern(path): (digest, mtime_ns) for path, digest, mtime_ns in json.loads(payload)}

        def check_aggregate(conn, col):
            # Outside the timing. Two product reads bracket the aggregate one: equal brackets mean no write landed
            # between the reads, so the aggregate dict must equal them.
            attempts = 0
            while True:
                attempts += 1
                before, aggregated, after = rows_read(conn, col), aggregate_read(conn, col), rows_read(conn, col)
                if before == after or attempts == 5:
                    break
            return {
                "equal": aggregated == before if before == after else None, "attempts": attempts,
                "rows": len(before), "aggregate_rows": len(aggregated), "col": col,
                "in_transaction": conn.in_transaction,
            }

        def _page_signatures(conn, col):
            if probe.signature_read == "aggregate":
                with probe.lock:
                    first = probe.check_signatures and probe.signature_check is None
                    if first:
                        probe.signature_check = {}
                if first:
                    check = check_aggregate(conn, col)
                    with probe.lock:
                        probe.signature_check = check
                read = aggregate_read
            else:
                read = rows_read
            started, cpu = time.perf_counter(), time.thread_time()
            signatures = None
            try:
                signatures = read(conn, col)
                return signatures
            finally:
                record_span("_page_signatures", started, cpu, rows=len(signatures) if signatures is not None else 0)

        from evermatter.vault_store import read as store_read

        self._patch(store, "_page_signatures", staticmethod(_page_signatures))
        self._patch(store, "_generation_signatures", spanned("_generation_signatures", store._generation_signatures))
        self._patch(store, "_page_unchanged_since", spanned("_page_unchanged_since", store._page_unchanged_since))
        self._patch(store_read, "serves_many", spanned("serves_many", store_read.serves_many))
        self._patch(store, "_request_admitted_paths", request_admitted_paths)
        self._patch(store, "_published_plan", _published_plan)
        self._patch(store, "_publish_verdicts", _publish_verdicts)
        for name in ("_snapshot_recall_rows", "_catalogue_rows"):
            self._patch(store, name, filling(name, store.__dict__[name]))
        self._patch(lexstore, "_released_cut", _released_cut)
        self._patch(lexstore, "deciding", probed_deciding)
        self._patch(lexstore, "_bounded_fill", _bounded_fill)
        for name in ("_decide_path", "_outcome_for_decision", "_record_outcome", "_receipt_bytes"):
            self._patch(egress, name, counting(name, getattr(egress, name)))
        for owner in (published_admission.AdmittedPredicate, egress.ReaderView):
            self._patch(owner, "__call__", visible_counter(owner.__dict__["__call__"]))

    def uninstall(self):
        while self.restore:
            owner, name, original = self.restore.pop()
            setattr(owner, name, original)

    def report(self):
        """The builds by caller, each figure per build, and the row fills and fill waits by stage."""
        with self.lock:
            calls, fills, waits = list(self.calls), dict(self.fills), dict(self.waits)
            spans, signature_calls = dict(self.spans), {stage: list(rows) for stage, rows in self.signature_calls.items()}
        by_caller = {}
        for stage in sorted({row["stage"] for row in calls}):
            rows = [row for row in calls if row["stage"] == stage]
            built = [row for row in rows if row["route"] != "reused_within_request"]

            def per_build(key, rows=built):
                return [row.get(key, 0) for row in rows]

            by_caller[stage] = {
                "builds": len(rows),
                "routes": {route: sum(row["route"] == route for row in rows) for route in {row["route"] for row in rows}},
                "visible": sorted({row["visible"] for row in rows}),
                "caller_release": sorted({row["caller_release"] for row in rows}),
                "writer_bound": sorted({row["writer_bound"] for row in rows}),
                "writer_operation": sorted({str(row["writer_operation"]) for row in rows}),
                "release_basis": sorted({json.dumps(row.get("release_basis"), sort_keys=True) for row in rows}),
                "distinct_snapshots": len({row.get("snapshot") for row in rows}),
                "candidates_per_build": per_build("candidates"),
                "visible_calls_per_build": per_build("visible_calls"),
                "decide_path_calls_per_build": per_build("_decide_path"),
                "outcome_for_decision_calls_per_build": per_build("_outcome_for_decision"),
                "record_outcome_calls_per_build": per_build("_record_outcome"),
                "receipt_bytes_calls_per_build": per_build("_receipt_bytes"),
                "wall_ms_per_build": per_build("wall_ms"),
                "cpu_ms_per_build": per_build("cpu_ms"),
                "live_loop_ms_per_build": per_build("live_loop_ms"),
                "live_loop_cpu_ms_per_build": per_build("live_loop_cpu_ms"),
                "decide_path_ms_per_build": per_build("_decide_path_ms"),
                "decide_path_cpu_ms_per_build": per_build("_decide_path_cpu_ms"),
                "outcome_ms_per_build": per_build("_outcome_for_decision_ms"),
                "recall_rows_ms_per_build": per_build("_snapshot_recall_rows_ms"),
                "recall_rows_cpu_ms_per_build": per_build("_snapshot_recall_rows_cpu_ms"),
                "fill_wait_ms_per_build": per_build("fill_wait_ms"),
                "fill_wait_cpu_ms_per_build": per_build("fill_wait_cpu_ms"),
                **{
                    f"{name}_{figure}_per_build": per_build(f"{name}{suffix}")
                    for name in ("_published_plan", "_generation_signatures", "_page_signatures", "_publish_verdicts",
                                 "serves_many", "_page_unchanged_since", "_released_cut")
                    for figure, suffix in (("calls", ""), ("ms", "_ms"), ("cpu_ms", "_cpu_ms"))
                },
                "_page_signatures_rows_per_build": per_build("_page_signatures_rows"),
            }
        return {
            "by_caller": by_caller,
            "builds": calls,
            "row_fills": [
                {"stage": stage, "inside_build": inside, "function": name, **figures}
                for (stage, inside, name), figures in sorted(fills.items(), key=lambda item: repr(item[0]))
            ],
            "fill_waits": [
                {"stage": stage, "inside_build": inside, "holder": holder, **figures}
                for (stage, inside, holder), figures in sorted(waits.items(), key=lambda item: repr(item[0]))
            ],
            "signature_read": self.signature_read,
            "signature_check": self.signature_check,
            "spans": [
                {"stage": stage, "inside_build": inside, "function": name, **figures}
                for (stage, inside, name), figures in sorted(spans.items(), key=lambda item: repr(item[0]))
            ],
            "page_signature_calls": signature_calls,
            "note": "thread CPU is the calling thread's; a decision the store thread answers shows as wall only; "
                    "spans nest: _published_plan holds _generation_signatures, which holds _page_signatures",
        }


class WaitProfile:
    """Where the owner activation thread spends its wall in a profiled arm, running or waiting.

    py-spy, a child of the arm, records the GIL holder (`--gil`) and every thread whether it runs or waits
    (`--idle`), both without pausing the process; on the owner thread a frame's idle samples less its GIL samples are
    its waits. An in-process sampler reads the owner thread's frames and its CPU clock every 5 ms, so each frame also
    carries thread CPU against wall. The sampler holds the GIL while it reads, so its samples land at GIL handoffs;
    py-spy's do not. The interval before each sample is charged to the frame that sample finds.
    """

    TOP = 40

    def __init__(self, label):
        self.label = label
        self.directory = Path(os.environ.get(PROFILE_DIR_ENV) or Path(os.environ.get("TMPDIR", "/tmp")) / "drill-profiles")
        self.spy = os.environ.get(PYSPY_ENV)
        self.processes = {}
        self.py_spy = {"binary": bool(self.spy and Path(self.spy).exists())}
        self.halt = threading.Event()
        self.owner = None
        self.sampler = None
        self.summary = {"samples": 0, "wall_ms": 0.0, "cpu_ms": 0.0, "max_gap_ms": 0.0}
        #: By the innermost frame, by the innermost product frame, and by the eight innermost frames.
        self.tables = {name: defaultdict(lambda: {"samples": 0, "wall_ms": 0.0, "cpu_ms": 0.0})
                       for name in ("leaf", "product", "stack")}

    @staticmethod
    def _allow_tracing():
        # Yama's ptrace_scope 1, the hosted runner's default, lets only an ancestor read a process. The arm names any
        # process as its tracer, so py-spy, its child, can read it without privileges.
        import ctypes

        return ctypes.CDLL(None, use_errno=True).prctl(0x59616D61, ctypes.c_ulong(-1), 0, 0, 0)

    def start(self, owner):
        self.owner = owner
        self.directory.mkdir(parents=True, exist_ok=True)
        if self.py_spy["binary"]:
            self.py_spy["prctl"] = self._allow_tracing()
            for mode in ("gil", "idle"):
                output = self.directory / f"{self.label}-{mode}.txt"
                log = (self.directory / f"{self.label}-{mode}.log").open("w", encoding="utf-8")
                process = subprocess.Popen(
                    [self.spy, "record", "--pid", str(os.getpid()), f"--{mode}", "--threads", "--nonblocking",
                     "--rate", "100", "--format", "raw", "--output", str(output)],
                    stdout=log, stderr=subprocess.STDOUT,
                )
                self.processes[mode] = (process, output, log)
        self.sampler = threading.Thread(target=self._sample, name="drill-sampler", daemon=True)
        self.sampler.start()

    @staticmethod
    def _where(frame):
        code = frame.f_code
        path = code.co_filename
        name = "evermatter/" + path.rsplit("/evermatter/", 1)[1] if "/evermatter/" in path else path.rsplit("/", 1)[-1]
        return f"{code.co_qualname} ({name}:{frame.f_lineno})", "/evermatter/" in path

    def _sample(self):
        ident = self.owner.ident
        clock = time.pthread_getcpuclockid(ident)
        last_wall, last_cpu = time.perf_counter(), time.clock_gettime(clock)
        while not self.halt.wait(SAMPLE_SECONDS) and self.owner.is_alive():
            frame = sys._current_frames().get(ident)
            try:
                cpu = time.clock_gettime(clock)
            except OSError:
                break
            wall = time.perf_counter()
            if frame is None:
                break
            stack, product = [], None
            while frame is not None and len(stack) < 8:
                where, ours = self._where(frame)
                stack.append(where)
                if ours and product is None:
                    product = where
                frame = frame.f_back
            wall_ms, cpu_ms = (wall - last_wall) * 1000, (cpu - last_cpu) * 1000
            last_wall, last_cpu = wall, cpu
            self.summary["samples"] += 1
            self.summary["wall_ms"] += wall_ms
            self.summary["cpu_ms"] += cpu_ms
            self.summary["max_gap_ms"] = max(self.summary["max_gap_ms"], wall_ms)
            for name, key in (("leaf", stack[0]), ("product", product or "(no product frame)"),
                              ("stack", ";".join(reversed(stack)))):
                entry = self.tables[name][key]
                entry["samples"] += 1
                entry["wall_ms"] += wall_ms
                entry["cpu_ms"] += cpu_ms

    def finish(self):
        self.halt.set()
        if self.sampler is not None:
            self.sampler.join(timeout=10)
        for mode, (process, output, log) in self.processes.items():
            # py-spy writes its recording when interrupted, as on Ctrl-C.
            process.send_signal(signal.SIGINT)
            try:
                returncode = process.wait(timeout=120)
            except subprocess.TimeoutExpired:
                process.kill()
                returncode = "killed"
            log.close()
            tail = Path(log.name).read_text(encoding="utf-8", errors="replace")[-600:]
            self.py_spy[mode] = {"returncode": returncode, "output": output.name,
                                 "bytes": output.stat().st_size if output.exists() else None, "log_tail": tail}

    def report(self):
        total = self.summary["wall_ms"] or None
        return {
            "label": self.label,
            "owner": {"name": self.owner.name, "ident": self.owner.ident, "native_id": self.owner.native_id}
            if self.owner else None,
            "py_spy": self.py_spy,
            "sampler": {**self.summary, "period_ms": SAMPLE_SECONDS * 1000},
            **{
                name: [
                    {"where": key, **figures, "wall_share": figures["wall_ms"] / total if total else None}
                    for key, figures in sorted(table.items(), key=lambda item: -item[1]["wall_ms"])[: self.TOP]
                ]
                for name, table in self.tables.items()
            },
            "note": "owner thread only; wall and cpu are the intervals charged to each frame; cpu is the owner "
                    "thread's CPU clock. py-spy's recordings carry every thread, named, in collapsed-stack form",
        }


def request_budget_exhausted():
    from evermatter import request_budget

    return request_budget.ReadBudgetExhausted


def rss_mb():
    with open("/proc/self/status") as status:
        for line in status:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    return None


def run_arm(root, output, kind, seconds, pages):
    """Warm as a service warms, then run the mix for `seconds` under the background load, and write the report."""
    from evermatter import index_sync, lexstore, read_engine, readiness, runtime_resources, warmup, writer_lease
    from evermatter.vault_store import projector

    timings = Timings()
    probe = AdmissionProbe(check_signatures=kind == "record")
    profile = WaitProfile(os.environ[PROFILE_ENV]) if os.environ.get(PROFILE_ENV) else None
    real_engine_for = read_engine.engine_for
    withheld = withheld_paths(pages)
    tombstoned = {linked_page(number, pages=pages)[0] for number in TOMBSTONED}
    originals = {}
    stop = threading.Event()
    peak = {"mb": rss_mb() or 0.0}
    stages = {name: {"ms": [], "cpu_ms": [], "requests": 0, "served": 0, "errors": 0, "unserved": {}} for name in STAGES}
    leaked, background = [0], {"uploads": 0, "upload_refusals": 0, "drain_passes": 0, "warm_passes": 0}
    guard = threading.Lock()

    def request(stage, function):
        started, cpu = time.perf_counter(), time.thread_time()
        try:
            outcome, reply = function()
            error = False
        except Exception as failure:  # noqa: BLE001 - a failed request is a stage that did not serve; the report counts it
            LOG.exception("%s failed", stage)
            outcome, reply, error = "error:" + type(failure).__name__, None, True
        served = outcome is None
        elapsed, cpu_ms = (time.perf_counter() - started) * 1000, (time.thread_time() - cpu) * 1000
        with guard:
            row = stages[stage]
            row["requests"] += 1
            row["served"] += bool(served)
            row["errors"] += error
            if outcome is not None:
                # Why a request did not serve, by the reply's own words: the next run names its cause from this.
                row["unserved"][outcome] = row["unserved"].get(outcome, 0) + 1
            row["ms"].append(elapsed)
            row["cpu_ms"].append(cpu_ms)
            if reply is not None:
                # A tombstone binds every caller; the policy's tag binds the restricted one alone.
                banned = withheld if stage == "activation/restricted" else tombstoned
                leaked[0] += len(banned.intersection(response_paths(reply)))
        return served

    def foreground(stage, function):
        THREAD.stage = stage
        while not stop.is_set():
            request(stage, function)

    index = [0]

    def save_once():
        with guard:
            index[0] += 1
            number = index[0]
        now = time.perf_counter()
        row = save(root, Save("remember", "remember", remember(f"Engine drill {kind} {number}")), number, now, now, 0)
        return (None if row["committed"] is True else "not_committed"), None

    def upload(number):
        local = 0
        while not stop.is_set():
            local += 1
            rel = f"Reference/Engine Upload {kind} {number} {local}.md"
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(f"# Upload {number} {local}\n\nA lantern ledger page.\n", encoding="utf-8")
            try:
                commit(root, refresh=(rel,))
                with guard:
                    background["uploads"] += 1
            except Exception:  # noqa: BLE001 - a busy boundary is the load's own refusal, counted
                with guard:
                    background["upload_refusals"] += 1
            stop.wait(0.2)

    def drain():
        while not stop.is_set():
            try:
                index_sync.drain_deferred_work(root)
                with guard:
                    background["drain_passes"] += 1
            except Exception:  # noqa: BLE001 - the pass reports its own failure; the load goes on
                LOG.exception("derived drain pass failed")
            stop.wait(1.0)

    def warm_pass():
        stop.wait(seconds / 3)
        if stop.is_set():
            return
        try:
            warmup.warm_all(root)
            with guard:
                background["warm_passes"] += 1
        except Exception:  # noqa: BLE001 - the pass is background load; its failure is reported, not fatal
            LOG.exception("warm-up pass failed")

    def busy():
        # Pure Python: it holds the interpreter whenever the scheduler lets it, as a service's own threads do.
        counter = 0
        while not stop.is_set():
            for number in range(2000):
                counter += number * number % 7

    def sample_rss():
        while not stop.is_set():
            current = rss_mb()
            if current:
                peak["mb"] = max(peak["mb"], current)
            stop.wait(0.2)

    readiness.reset()
    readiness.manage_runtime()
    runtime_resources.configure_gil_switch_interval()
    with store_thread(root, startup_seconds=1800, shutdown_seconds=120):
        projections = projector.Projector(root)
        projections.start()
        try:
            # The store-mode start of the Records and served save drills: the store is admitted, the projector runs,
            # the vault's history pages are published, and a save has committed, so the writer lease is held and no
            # handoff is open when the window begins. A request before that answers COLLECTION_STORE_BUSY, and the
            # store's scope pass refuses to write without the lease.
            _until(lambda: writer_lease.get_manager().status().get("collection_store", {}).get("status") == "admitted",
                   seconds=1800)
            _until(lambda: views_settled(root), seconds=1800)
            warm_half(root, (kind,), "read-engine-drill")
            service_warm_up(root)
            # One pass of the mix before the window, so every engine reads warm caches and a recording run has
            # seen each query. The warm-up's own requests are not in the figures. The window opens only once both
            # activations serve; an arm that never gets there reports it, and the verdict refuses the run.
            readiness_report = await_served_activations(root)
            keyword_find(root)
            resolved = read_engine.resolve(root).as_dict()
            admitted_build = ("_admitted_corpus_statistics", "_request_admitted_paths")
            originals = {name: getattr(lexstore.LexicalStore, name) for name in admitted_build}
            read_engine.engine_for = lambda vault: TimedEngine(real_engine_for(vault), timings)
            for name, original in originals.items():
                setattr(lexstore.LexicalStore, name, timings.wrap("admitted_build." + name, original))
            # Outermost, so its post-build release-basis read stays out of the `admitted_build` timings.
            probe.install()
            cpu_before, began = time.process_time(), time.perf_counter()
            threads = [
                threading.Thread(target=foreground, args=(stage, function), name=stage, daemon=True)
                for stage, function in (
                    ("activation/owner", lambda: activation(root, False)),
                    ("activation/restricted", lambda: activation(root, True)),
                    ("find", lambda: keyword_find(root)),
                    ("save", save_once),
                )
            ] + [threading.Thread(target=upload, args=(n,), name=f"upload-{n}", daemon=True) for n in range(UPLOAD_THREADS)] + [
                threading.Thread(target=target, name=target.__name__, daemon=True)
                for target in (drain, warm_pass, busy, sample_rss)
            ]
            for thread in threads:
                thread.start()
            if profile is not None:
                profile.start(threads[0])
            time.sleep(seconds)
            stop.set()
            for thread in threads:
                thread.join(timeout=300)
            wall = time.perf_counter() - began
            cpu = time.process_time() - cpu_before
        finally:
            if profile is not None:
                profile.finish()
            probe.uninstall()
            read_engine.engine_for = real_engine_for
            for name, original in originals.items():
                setattr(lexstore.LexicalStore, name, original)
            projections.stop()
    requests = sum(row["requests"] for row in stages.values())
    tape_by_stage = {stage: {op: dict(outcomes) for op, outcomes in ops.items()} for stage, ops in timings.tape.items()}
    operations = {
        name.removeprefix("index."): {
            "calls": len(values), "p50_ms": percentile(values, 50), "p95_ms": percentile(values, 95),
            "cpu_total_ms": sum(timings.cpu[name]), "cpu_p95_ms": percentile(timings.cpu[name], 95),
        }
        for name, values in timings.values.items() if name.startswith("index.")
    }
    report = {
        "kind": kind, "engine": resolved, "seconds": wall, "stages": stages,
        "ready_before_window": readiness_report,
        "index_operations": operations,
        # Every taped engine of this process: the recorder reports as `python`, the replay as `oracle`.
        "tape": {"engines": read_engine.report()["engines"], "by_stage": tape_by_stage},
        # Python builds the admitted set on every engine (D5), so both arms of a pair report it, by stage.
        "admitted_set_build_ms": {
            name.removeprefix("admitted_build."): {
                "calls": len(values), "total_ms": sum(values), "p95_ms": percentile(values, 95),
                "cpu_total_ms": sum(timings.cpu[name]), "cpu_p95_ms": percentile(timings.cpu[name], 95),
                "by_stage_total_ms": dict(timings.staged[name]),
            }
            for name, values in timings.values.items() if name.startswith("admitted_build.")
        },
        # Which route each build took, what it decided live and receipted, and its row fills and fill waits.
        "admission_probe": probe.report(),
        # Where the owner activation thread ran and waited, in the profiled pairs only.
        "wait_profile": profile.report() if profile is not None else None,
        "peak_rss_mb": peak["mb"],
        "python_cpu_ms_per_request": cpu * 1000 / requests if requests else None,
        "second_decision_rejections": None,
        "second_decision_note": "the count lands with the engine's second decision (task 3.3); the seam reports what a caller was shown",
        "leaked_withheld_paths": leaked[0],
        "background": background,
        "switch_interval_s": sys.getswitchinterval(),
        "embeddings": "off" if os.environ.get("EVERMATTER_DISABLE_EMBEDDINGS") else "on",
    }
    Path(output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    # After the report is written, so the artifact keeps the comparison that failed the arm.
    assert (probe.signature_check or {}).get("equal") is not False, probe.signature_check


# --------------------------------------------------------------------------------------------------------------- #
# The drill
# --------------------------------------------------------------------------------------------------------------- #


def conditions(pages, links):
    """What every arm measures under, each choice with its reason, so a reader can tell what the figures bound."""
    from evermatter import request_budget

    return {
        "door": {
            "surface": "mcp", "request_budget_seconds": request_budget.budget_seconds(),
            "why": "the live MCP path's request budget, which the save stage already runs under; the REST and CLI "
                   "doors' activation budget ends a contended turn before its slice reaches the index stages",
        },
        "vault": {
            "pages": pages, "hub_links": links, "corpus": "generated linked notes, each matching the turn's words",
            "why": "the engines job defaults to spike 1's smaller corpus size, so that a contended arm completes "
                   "enough requests in its window for a p95; the load target stays selectable",
        },
        "background": {
            "upload_threads": UPLOAD_THREADS, "derived_drain": True, "warm_up_passes": 1, "busy_threads": 1,
            "why": "D13's background load, at the service's switch interval (each arm reports it)",
        },
        "find": {
            "caller": "owner",
            "note": "an owner's keyword find ranks on the catalogue, which stays in Python (D4), so it reaches no "
                    "engine operation and its ratio bounds no core",
        },
    }


def run_subprocess_arm(root, state, arm_dir, vault_id, kind, env, seconds, pages):
    """Run one arm on a copy of the seed. The placement manifest binds the resolved vault path, so the copy takes the
    seed's path only while its process runs."""
    output = arm_dir / f"{kind}.json"
    (arm_dir / "vault").rename(root)
    (arm_dir / "state").rename(state)
    try:
        process = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), str(root), str(output), kind, str(seconds), str(pages)],
            env=drill_subprocess_env() | env | {
                "EVERMATTER_WRITER_LEASE_VAULT_ID": vault_id,
                "EVERMATTER_WRITER_LEASE_STATE_DIR": str(arm_dir / "lease"),
                "EVERMATTER_WRITER_LEASE_TTL": "30",
            },
            timeout=int(seconds) + 5400, check=False,
        )
        returncode = process.returncode
    except subprocess.TimeoutExpired:
        returncode = None
    finally:
        root.rename(arm_dir / "vault")
        state.rename(arm_dir / "state")
    return (json.loads(output.read_text(encoding="utf-8")) if output.exists() else None), returncode


@pytest.mark.skipif(not REPORT, reason="Explicit load drill")
@pytest.mark.timeout(int(os.environ.get("EVERMATTER_READ_ENGINE_DRILL_TIMEOUT_SECONDS", "19800")))
def test_read_engine_contention_drill(stored, tmp_path, monkeypatch, coordinator_url):  # noqa: F811
    from evermatter import state_paths
    from evermatter.writer_lease import LeaseConfig, LeaseCoordinatorClient

    # As the served save and Records drills run: the suite's corpus cache is off, and each save would then build the
    # whole corpus on the store thread and outlast its wait. The arms inherit this environment.
    monkeypatch.delenv("EVERMATTER_DISABLE_CORPUS_CACHE", raising=False)
    assert len(ENGINES) == 2 and set(ENGINES) <= {"python", "oracle"}, ENGINES
    first, second = ENGINES
    pages = GENERATED
    # Half the pages link to the hub, as at the store-mode drill's load target, whatever size the run sets.
    links = min(pages, int(os.environ.get("EVERMATTER_ADMISSION_DRILL_LINKS", str(pages // 2))))
    report = {
        "schema_version": 1, "pages": pages, "hub_links": links, "host": host_identity(), "engines": list(ENGINES),
        "repeats": REPEATS, "seconds_per_arm": SECONDS, "state": "partial", "arms": {},
        "conditions": conditions(pages, links),
    }
    if os.environ.get("GITHUB_ACTIONS") == "true":
        report["runner"] = {key.lower(): os.environ.get(key) for key in (
            "RUNNER_NAME", "RUNNER_OS", "RUNNER_ARCH", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_SHA",
        )}
    report_path = Path(REPORT)
    report["tombstoned"] = sorted(prepare_seed(stored, pages, links).values())
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    state = state_paths.state_store_root()
    seed_config = LeaseConfig.from_env()
    assert seed_config.url == coordinator_url
    seed_fence = LeaseCoordinatorClient(seed_config).collection_store_fence()
    assert seed_fence.enrolled
    seed = tmp_path / "engine-seed"
    seed.mkdir()
    stored.rename(seed / "vault")
    state.rename(seed / "state")
    tape = tmp_path / "oracle.tape"
    arms, recording = {}, None

    def arm(label, kind, env, seconds):
        arm_dir = tmp_path / label.replace("/", "-")
        shutil.copytree(seed, arm_dir)
        vault_id = f"read-engine-drill-{label.replace('/', '-')}"
        operator = LeaseCoordinatorClient(replace(seed_config, vault_id=vault_id, token=OPERATOR_SECRET))
        fence = operator.transition_collection_store_fence(expected_generation=0, store_id=seed_fence.store_id)
        assert fence.generation == seed_fence.generation
        try:
            data, returncode = run_subprocess_arm(stored, state, arm_dir, vault_id, kind, env, seconds, pages)
        finally:
            # Each arm's copy is the size of the vault: keep one on disk at a time.
            shutil.rmtree(arm_dir, ignore_errors=True)
        report["arms"][label] = {"returncode": "timed out" if returncode is None else returncode, **(data or {})}
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        assert returncode == 0 and data is not None, (label, returncode)
        return data

    try:
        if "oracle" in ENGINES:
            # The recording is a warm run of the python engine, on a copy of its own and never measured. Its window
            # is as long as a measured arm's, so the saves and uploads walk the vault through the same sizes and a
            # query whose row limit grows with the corpus asks nothing the tape lacks.
            recording = arm("record", "record", {"EVERMATTER_READ_ENGINE": "python", "EVERMATTER_READ_ORACLE_RECORD": str(tape)}, SECONDS)
        # A recording that captured nothing leaves the oracle nothing to replay: the measured arms would compare
        # python with python, so they do not run, and the verdict reports the run INVALID with its reasons.
        for repeat in range(REPEATS if "oracle" not in ENGINES or tape_totals(recording)["recorded"] else 0):
            # A/B on even repeats and B/A on odd ones, so a slow runner minute reaches both engines alike.
            for engine in (ENGINES if repeat % 2 == 0 else ENGINES[::-1]):
                env = {"EVERMATTER_READ_ENGINE": engine}
                if repeat in PROFILED_REPEATS:
                    env[PROFILE_ENV] = f"{repeat}-{engine}"
                if engine == "oracle":
                    env["EVERMATTER_READ_ORACLE_REPLAY"] = str(tape)
                arms[(repeat, engine)] = arm(f"{repeat}/{engine}", "measure", env, SECONDS)
    finally:
        (seed / "vault").rename(stored)
        (seed / "state").rename(state)
    report["verdict"] = verdict(arms, first, second, repeats=REPEATS, record=recording)
    report["state"] = "measured"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["verdict"]["line"])  # noqa: T201 - the drill's verdict line, read in the job's log


if __name__ == "__main__":
    root_arg, output_arg, kind_arg, seconds_arg, pages_arg = sys.argv[1:]
    run_arm(Path(root_arg), Path(output_arg), kind_arg, float(seconds_arg), int(pages_arg))
