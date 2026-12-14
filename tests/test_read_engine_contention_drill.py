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

The oracle engine replays a tape that one extra `python` run records first, on its own copy of the vault.
The embedding and CLIP lanes stay off on hosted runners (no model), so the index stages measured here are the
lexical ones that activation, find and the carry run: the vector and CLIP seams are covered by the seam tests.
"""

from __future__ import annotations

import json
import logging
import math
import os
import shutil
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
#: The engine operations whose time and served share the report names.
INDEX_OPERATIONS = (
    "admitted_frequencies", "admitted_rank", "carry_statistics", "select_chunks", "search", "best_chunks",
    "search_semantic_units", "clip_search_above_chance", "dense_reading", "related_band",
)
#: Every tenth generated page carries the tag that the restricted caller's policy withholds.
WITHHELD_EVERY = 10
TOMBSTONED = (10, 20, 30)
UPLOAD_THREADS = 2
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


def verdict(arms, first, second, *, repeats):
    """The bar of D13 for two engines: the median of the pairs, each figure computed from the arms alone.

    `arms` maps `(repeat, engine)` to the arm's report. A figure that cannot be computed is None and fails the
    bar that needs it: an unknown is never a pass.
    """
    figures = {"engines": [first, second], "repeats": repeats, "pairs": []}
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
    figures["met"] = all(checks.values())
    owner = figures["median_p95_ratio"]["activation/owner"]
    figures["line"] = (
        f"READ ENGINE DRILL {'MET' if figures['met'] else 'MISSED'} the bar: {second}/{first} activation p95 "
        f"{'unknown' if owner is None else f'{owner:.2f}'}x (bound {BOUND}x), "
        + ", ".join(f"{name}={'ok' if ok else 'MISS'}" for name, ok in checks.items())
    )
    return figures


def arm_fixture(ms_by_stage, *, served=None, rss=100.0, leaked=0):
    return {
        "stages": {stage: {"ms": list(values), "requests": len(values), "served": len(values) if served is None else served}
                   for stage, values in ms_by_stage.items()},
        "peak_rss_mb": rss, "leaked_withheld_paths": leaked,
    }


def paired(first_ms, second_ms, **second):
    stages = ("activation/owner", "activation/restricted", "find", "save")
    return {
        (repeat, name): arm_fixture({stage: ms for stage in stages}, **extra)
        for repeat in range(3)
        for name, ms, extra in (("python", first_ms, {}), ("oracle", second_ms, second))
    }


def test_the_bar_is_met_only_when_every_figure_is_known_and_inside_it():
    met = verdict(paired([100] * 20, [60] * 20), "python", "oracle", repeats=3)
    assert met["met"], met["line"]
    assert "MET the bar" in met["line"]
    assert not verdict(paired([100] * 20, [90] * 20), "python", "oracle", repeats=3)["met"]
    # A degraded stage is not served, so degrading cannot meet the bar.
    assert not verdict(paired([100] * 20, [10] * 20, served=1), "python", "oracle", repeats=3)["checks"]["served_share"]
    assert not verdict(paired([100] * 20, [60] * 20, rss=130.0), "python", "oracle", repeats=3)["checks"]["memory"]
    assert not verdict(paired([100] * 20, [60] * 20, leaked=1), "python", "oracle", repeats=3)["checks"]["no_withheld_path_released"]
    # A missing pair is unknown, and unknown fails.
    missing = paired([100] * 20, [60] * 20)
    del missing[(2, "oracle")]
    assert not verdict(missing, "python", "oracle", repeats=3)["met"]


def test_the_slowest_repeat_of_the_second_engine_must_beat_the_fastest_of_the_first():
    arms = paired([100] * 20, [60] * 20)
    arms[(1, "oracle")] = arm_fixture({stage: [200] * 20 for stage in STAGES})  # one slow repeat, the median holds
    figures = verdict(arms, "python", "oracle", repeats=3)
    assert figures["median_p95_ratio"]["activation/owner"] == pytest.approx(0.6)
    assert not figures["checks"]["slowest_second_beats_fastest_first"]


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


def activation(root, restricted):
    """One activation turn through the dispatcher, as the owner or as the restricted external caller."""
    import contextlib

    from evermatter import commands, writer_lease
    from evermatter.governance.principal import library_scope, request_scope

    command = next(command for command in commands.COMMANDS if command.name == "activate_context")
    with library_scope(), request_scope(EXTERNAL) if restricted else contextlib.nullcontext():
        packet = writer_lease.invoke_command(command, root, turn=RECALL_TURN, max_chars=8000)
    # A lane that did not run is a stage that did not serve: the drill never counts an abstention as an answer.
    served = not packet["abstained"] and all(packet[lane]["state"] == "ready" for lane in ("map", "turn_slice"))
    return served, packet


def keyword_find(root):
    from evermatter import find

    hits = find.find(root, query="lantern lighthouse", mode="keyword", scope="kb-only", limit=15)
    return bool(hits), hits


class Timings:
    """Durations by name, kept per thread-safe append."""

    def __init__(self):
        self.lock = threading.Lock()
        self.values = defaultdict(list)

    def add(self, name, milliseconds):
        with self.lock:
            self.values[name].append(milliseconds)

    def wrap(self, name, function):
        def timed(*args, **kwargs):
            started = time.perf_counter()
            try:
                return function(*args, **kwargs)
            finally:
                self.add(name, (time.perf_counter() - started) * 1000)

        return timed


class TimedEngine:
    """The engine of a vault with each index operation timed. Everything else passes through."""

    def __init__(self, engine, timings):
        self._engine, self._timings = engine, timings

    def __getattr__(self, name):
        attribute = getattr(self._engine, name)
        return self._timings.wrap("index." + name, attribute) if name in INDEX_OPERATIONS else attribute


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
    real_engine_for = read_engine.engine_for
    withheld = withheld_paths(pages)
    tombstoned = {linked_page(number, pages=pages)[0] for number in TOMBSTONED}
    originals = {}
    stop = threading.Event()
    peak = {"mb": rss_mb() or 0.0}
    stages = {name: {"ms": [], "cpu_ms": [], "requests": 0, "served": 0, "errors": 0} for name in STAGES}
    leaked, background = [0], {"uploads": 0, "upload_refusals": 0, "drain_passes": 0, "warm_passes": 0}
    guard = threading.Lock()

    def request(stage, function):
        started, cpu = time.perf_counter(), time.thread_time()
        try:
            served, reply = function()
            error = False
        except Exception:  # noqa: BLE001 - a failed request is a stage that did not serve; the report counts it
            LOG.exception("%s failed", stage)
            served, reply, error = False, None, True
        elapsed, cpu_ms = (time.perf_counter() - started) * 1000, (time.thread_time() - cpu) * 1000
        with guard:
            row = stages[stage]
            row["requests"] += 1
            row["served"] += bool(served)
            row["errors"] += error
            row["ms"].append(elapsed)
            row["cpu_ms"].append(cpu_ms)
            if reply is not None:
                # A tombstone binds every caller; the policy's tag binds the restricted one alone.
                banned = withheld if stage == "activation/restricted" else tombstoned
                leaked[0] += len(banned.intersection(response_paths(reply)))
        return served

    def foreground(stage, function):
        while not stop.is_set():
            request(stage, function)

    index = [0]

    def save_once():
        with guard:
            index[0] += 1
            number = index[0]
        now = time.perf_counter()
        row = save(root, Save("remember", "remember", remember(f"Engine drill {kind} {number}")), number, now, now, 0)
        return row["committed"] is True, None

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
            # seen each query. The warm-up's own requests are not in the figures.
            for restricted in (False, True):
                activation(root, restricted)
            keyword_find(root)
            resolved = read_engine.resolve(root).as_dict()
            admitted_build = ("_admitted_corpus_statistics", "_request_admitted_paths")
            originals = {name: getattr(lexstore.LexicalStore, name) for name in admitted_build}
            read_engine.engine_for = lambda vault: TimedEngine(real_engine_for(vault), timings)
            for name, original in originals.items():
                setattr(lexstore.LexicalStore, name, timings.wrap("admitted_build." + name, original))
            cpu_before, began = time.process_time(), time.perf_counter()
            threads = [
                threading.Thread(target=foreground, args=(stage, function), daemon=True)
                for stage, function in (
                    ("activation/owner", lambda: activation(root, False)),
                    ("activation/restricted", lambda: activation(root, True)),
                    ("find", lambda: keyword_find(root)),
                    ("save", save_once),
                )
            ] + [threading.Thread(target=upload, args=(n,), daemon=True) for n in range(UPLOAD_THREADS)] + [
                threading.Thread(target=target, daemon=True) for target in (drain, warm_pass, busy, sample_rss)
            ]
            for thread in threads:
                thread.start()
            time.sleep(seconds)
            stop.set()
            for thread in threads:
                thread.join(timeout=300)
            wall = time.perf_counter() - began
            cpu = time.process_time() - cpu_before
        finally:
            read_engine.engine_for = real_engine_for
            for name, original in originals.items():
                setattr(lexstore.LexicalStore, name, original)
            projections.stop()
    requests = sum(row["requests"] for row in stages.values())
    taped = [engine for engine in read_engine.report()["engines"] if engine["engine"] == "oracle"]
    operations = {
        name.removeprefix("index."): {"calls": len(values), "p50_ms": percentile(values, 50), "p95_ms": percentile(values, 95)}
        for name, values in timings.values.items() if name.startswith("index.")
    }
    report = {
        "kind": kind, "engine": resolved, "seconds": wall, "stages": stages,
        "index_operations": operations,
        "oracle": taped[0] if taped else None,
        "admitted_set_build_ms": {
            name.removeprefix("admitted_build."): {"calls": len(values), "total_ms": sum(values), "p95_ms": percentile(values, 95)}
            for name, values in timings.values.items() if name.startswith("admitted_build.")
        },
        "peak_rss_mb": peak["mb"],
        "python_cpu_ms_per_request": cpu * 1000 / requests if requests else None,
        "second_decision_rejections": None,
        "second_decision_note": "the count lands with the engine's second decision (task 3.3); the seam reports what a caller was shown",
        "leaked_withheld_paths": leaked[0],
        "background": background,
        "embeddings": "off" if os.environ.get("EVERMATTER_DISABLE_EMBEDDINGS") else "on",
    }
    Path(output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------------------------------------------- #
# The drill
# --------------------------------------------------------------------------------------------------------------- #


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
    links = min(pages, int(os.environ.get("EVERMATTER_ADMISSION_DRILL_LINKS", str(pages))))
    report = {
        "schema_version": 1, "pages": pages, "hub_links": links, "host": host_identity(), "engines": list(ENGINES),
        "repeats": REPEATS, "seconds_per_arm": SECONDS, "state": "partial", "arms": {},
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
    arms = {}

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
            # The recording is a warm run of the python engine, on a copy of its own and never measured.
            arm("record", "record", {"EVERMATTER_READ_ENGINE": "python", "EVERMATTER_READ_ORACLE_RECORD": str(tape)}, min(SECONDS, 60))
        for repeat in range(REPEATS):
            # A/B on even repeats and B/A on odd ones, so a slow runner minute reaches both engines alike.
            for engine in (ENGINES if repeat % 2 == 0 else ENGINES[::-1]):
                env = {"EVERMATTER_READ_ENGINE": engine}
                if engine == "oracle":
                    env["EVERMATTER_READ_ORACLE_REPLAY"] = str(tape)
                arms[(repeat, engine)] = arm(f"{repeat}/{engine}", "measure", env, SECONDS)
    finally:
        (seed / "vault").rename(stored)
        (seed / "state").rename(state)
    report["verdict"] = verdict(arms, first, second, repeats=REPEATS)
    report["state"] = "measured"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["verdict"]["line"])  # noqa: T201 - the drill's verdict line, read in the job's log


if __name__ == "__main__":
    root_arg, output_arg, kind_arg, seconds_arg, pages_arg = sys.argv[1:]
    run_arm(Path(root_arg), Path(output_arg), kind_arg, float(seconds_arg), int(pages_arg))
