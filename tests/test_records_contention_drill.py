"""The contended Records cell of the store load drill.

OpenSpec serve-records-reads-from-the-last-commit, design Proof. One service holds a Records collection at each
size while a synthetic maintenance job runs units back to back, some longer than the mutation timeout. The
saver targets the vault's rate in the linked collection, which the inspection and the title lookup read again,
and the report measures the rate it commits; the page's collection keeps its stated size. Several
clients read without pause, one of them restricted. Owners rotate a filtered page, its SQL equivalent,
a title lookup and an inspection of link counts. The page joins the outer snapshot. The other reads
check their contributors again before release.
Two arms alternate, with readers and without, so that readers' cost to a save shows as a paired difference.
An idle cell reads the same bars with no job and no saves. The test reports measurements; it asserts none,
so a bar that a stage has not reached yet reads as its "before". Dispatched through
`.github/workflows/store-load-drill.yml`.

A create cell runs the contended load with readers and makes one routine create of a new collection with its
first row (OpenSpec publish-collection-creates-off-boundary, task 5.1). The load goes on until the store serves
the new collection. The cell reports the create's answer and request time, each replica copy against the deadline
that the code gave it, the write-ahead log's growth and the saves that committed during each copy, and the longest
holds of the vault boundary against the mutation timeout. The workflow runs the same module on the merge base
with main, or on the ref that its dispatch names, where the create publishes under the boundary: that run is the
"before". After the last size, the report also times the service stop and its holds of the vault boundary.
"""

from __future__ import annotations

import itertools
import json
import os
import random
import statistics
import struct
import threading
import time
import uuid
from collections import Counter
from contextlib import ExitStack, closing, nullcontext
from dataclasses import replace
from pathlib import Path
from unittest import mock

import pytest
from test_collection_store_importer import ndjson, write_source
from test_collection_store_service import (
    CID,
    MAPPING,
    OWNER,
    SOURCE,
    call,
    imported,
    runtime,
    store_meta,
)
from test_collection_store_service import service as service  # noqa: F401  (the pytest fixture)
from test_records_read_routes_agree import LINKED, a_collection_with_a_link
from test_records_reads_last_commit import a_collection_with_title_lookup

from evermatter import access, call_spans, mutation_lock, writer_lease
from evermatter.cli_ops import OpError
from evermatter.collection_store import admission, authority, connection, replica, snapshot
from evermatter.collection_store.connection import CollectionStoreError
from evermatter.governance.principal import ClientBinding, RequestPrincipal, request_scope

pytestmark = pytest.mark.skipif(not os.environ.get("EVERMATTER_RECORDS_DRILL_REPORT"), reason="Explicit load drill")

RESTRICTED = RequestPrincipal(audience_id="drill-restricted-caller", surface="mcp")
NOT_MEASURED = {"status": "not_measured"}
#: A routine create's own check of the acknowledged head, read before the service fixture replaces it: the fixture
#: makes it wait for the renewal so that a test reads one answer, and the drill measures the answer that the service
#: gives. Main's code before the change has no such check, so this is None there.
CONFIRM_PENDING_CREATE = getattr(admission, "confirm_pending_create", None)
#: How often the create cell samples the write-ahead log and polls for the new collection.
SAMPLE_SECONDS = 0.1
#: The wal-index header at the start of a store's "-shm" file, in SQLite's documented format (walformat.html):
#: native byte order, with the page size at byte 14, the frames in the log at byte 16 and the log's salt at byte 32.
#: The same 48 bytes follow it as a second copy, and a reader trusts the header only when both copies match.
WAL_INDEX_HEADER = struct.Struct("=14xHI12x8s8x")
#: The bytes that each log frame adds before its page.
WAL_FRAME_HEADER_BYTES = 24
#: The pause before the create cell sends its create again after a refusal that committed nothing and asks for a
#: retry, as an agent does.
RETRY_SECONDS = 1.0


def setting(name, default):
    return type(default)(os.environ.get(f"EVERMATTER_RECORDS_DRILL_{name}", default))


def load_rows(root, have, want):
    """Import rows `have`..`want` of the generated collection, and wait for the import to finish."""
    write_source(root, ndjson({"title": f"Drill row {i}", "count": i} for i in range(have, want)), SOURCE)
    job = imported(root, mode="start", source_ref=SOURCE, format="ndjson", mapping=MAPPING)
    while (status := imported(root, mode="status", continuation=job["continuation"]))["state"] == "running":
        time.sleep(0.5)
    # A stopped import can leave a smaller collection that makes both filters appear fast.
    assert status["state"] == "complete", status["state"]
    assert status["rows"]["imported"] == want - have
    assert status["rows"]["restated_existing"] == 0


def percentile(values, share):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))] if ordered else None


def paired_interval(repeats, *, resamples=2000, seed=0):
    """The mean per-case difference between two arms' saves, with a bootstrap 95% interval.

    ``repeats`` holds one (readers, no readers) pair of save lists per repeat. A case is one
    scheduled save of one repeat, so a pair never joins saves of two repeats or policy windows;
    a repeat's longer arm leaves its extra saves unpaired, and the report counts them.
    """
    pairs = [a - b for readers, without in repeats for a, b in zip(readers, without, strict=False)]
    unpaired = sum(abs(len(readers) - len(without)) for readers, without in repeats)
    if len(pairs) < 3:
        return {"status": "too_few_pairs", "pairs": len(pairs), "unpaired": unpaired}
    pick = random.Random(seed)
    means = sorted(statistics.fmean(pick.choices(pairs, k=len(pairs))) for _ in range(resamples))
    low, high = means[int(0.025 * resamples)], means[int(0.975 * resamples)]
    return {"status": "measured", "pairs": len(pairs), "unpaired": unpaired,
            "mean_ms": statistics.fmean(pairs),
            "low_ms": low, "high_ms": high, "includes_zero": low <= 0 <= high}


def traced(work):
    """``work``'s result or error with the spans it recorded, so that a refused read still shows its route and exit."""
    token = f"records-drill-{threading.get_ident()}"
    handle = call_spans.MCP_CALL_TOKEN.set(token)
    result = error = None
    try:
        result = work()
    except Exception as raised:  # noqa: BLE001 - every outcome is a measurement
        error = raised
    finally:
        spans = call_spans.pop_call_spans(token)
        call_spans.MCP_CALL_TOKEN.reset(handle)
    return result, error, spans


def outcome(error):
    if isinstance(error, (OpError, CollectionStoreError)):
        return error.code
    return type(error).__name__


def wal_log(store_path):
    """The store log's frames, frame size and salt from its wal-index header, or None while none reads whole.

    The log file's size alone undercounts: after a checkpoint SQLite writes the log again from its start, so frames
    written into the reused part never grow the file.
    """
    try:
        with open(f"{store_path}-shm", "rb") as index:
            header = index.read(2 * WAL_INDEX_HEADER.size)
    except FileNotFoundError:
        return None
    if len(header) < 2 * WAL_INDEX_HEADER.size or header[:WAL_INDEX_HEADER.size] != header[WAL_INDEX_HEADER.size:]:
        return None  # a writer is between the two copies; the next reading sees the header whole
    page, frames, salt = WAL_INDEX_HEADER.unpack_from(header)
    return frames, WAL_FRAME_HEADER_BYTES + (65536 if page == 1 else page), salt  # 1 encodes 65,536


def frames_written(logs):
    """The frames written to the log across these readings in time order, or None with fewer than two.

    A changed salt means the log started again from its start, so its frames then are all new. Frames written
    between a reading and such a restart are missed, so the count is a lower bound at the sampling interval.
    """
    readings = [log for log in logs if log is not None]
    if len(readings) < 2:
        return None
    return sum(after[0] - before[0] if after[2] == before[2] else after[0]
               for before, after in itertools.pairwise(readings))


def boundary_holds(manager, root, record):
    """A patch that passes each outer hold of ``root``'s vault boundary to ``record`` as the lock times it."""
    lock_path = manager._mutation_coordinator_for(root).lock_path
    record_timing = mutation_lock._record_timing

    def timed(coordinator, timing):
        if coordinator.lock_path == lock_path:
            record(timing)
        return record_timing(coordinator, timing)

    return mock.patch.object(mutation_lock, "_record_timing", timed)


def timed_stop(service, rows, deadline_seconds):
    """Stop the service, timing the stop and each of its holds of the vault boundary (the stop flush's hold).

    It runs once, after the last size's cells and with no load, so every cell keeps its running service.
    """
    holds = []
    started = time.monotonic()
    with boundary_holds(service.manager, service.root,
                        lambda timing: holds.append({"ms": timing["hold_ms"], "operation": timing["operation"]})):
        try:
            service.stop(deadline=started + deadline_seconds)
        except Exception as error:  # noqa: BLE001 - every outcome is a measurement
            stopped = outcome(error)
        else:
            stopped = "stopped"
    return {
        "rows": rows, "outcome": stopped, "stop_seconds": time.monotonic() - started,
        "longest_hold_ms": max((hold["ms"] for hold in holds), default=None),
        "longest_holds": sorted(holds, key=lambda hold: hold["ms"], reverse=True)[:5],
    }


def routed(root):
    """The collections that the vault's marker routes to the store. Main's tests lack the service tests' helper."""
    return {entry["collection_id"] for entry in json.loads(authority.read_marker(root))["collections"]}


class CreateProbe:
    """One routine create of a new collection with its first row, made while a cell's load runs, and what it cost.

    It times each replica publication against the deadline that the code passed it, and the snapshot copy inside
    it. `publish_replica` holds the vault boundary throughout; `publish_replica_concurrently` copies outside it.
    It samples the store's write-ahead log and times each outer hold of the vault boundary.
    """

    def __init__(self, cell, title, wait_seconds):
        self.cell, self.title, self.wait_seconds = cell, title, wait_seconds
        self.lock = threading.Lock()
        self.local = threading.local()
        self.publications, self.holds, self.wal = [], [], []
        self.store_path = connection.store_path(cell.root)
        self.wal_path = Path(f"{self.store_path}-wal")
        self.request_ids = []  # one per attempt: a refused attempt committed nothing, so a resend is a new call
        self.refusals = Counter()  # the attempts refused before a commit, by code
        self.first_attempt_at = self.started_at = self.answered_at = self.served_at = self.waited_until = None
        self.reply = self.error = self.collection_id = None
        self.first_rows = None

    def patches(self):
        stack = ExitStack()
        for module, name, wrap in (
            (replica, "publish_replica", self.timed_publication("publish_replica")),
            (replica, "publish_replica_concurrently", self.timed_publication("publish_replica_concurrently")),
            (snapshot, "_collection_fill", self.timed_fill),
        ):
            stack.enter_context(mock.patch.object(module, name, wrap(getattr(module, name))))
        stack.enter_context(boundary_holds(self.cell.manager, self.cell.root, self.hold))
        if CONFIRM_PENDING_CREATE is not None:
            stack.enter_context(mock.patch.object(admission, "confirm_pending_create", CONFIRM_PENDING_CREATE))
        return stack

    def timed_publication(self, function):
        def wrap(publish):
            def timed(*args, deadline, **kwargs):
                started = time.monotonic()
                record = {"function": function, "thread": threading.current_thread().name, "started_at": started,
                          "ceiling_seconds": deadline - started, "fills": []}
                with self.lock:
                    self.publications.append(record)
                self.local.publication = record
                try:
                    result = publish(*args, deadline=deadline, **kwargs)
                except BaseException as error:
                    record["outcome"] = outcome(error)
                    raise
                finally:
                    record["finished_at"] = time.monotonic()
                    self.local.publication = None
                record.update(outcome=result.status, commit_seq=result.commit_seq,
                              stopped=getattr(result, "stopped", None))
                return result
            return timed
        return wrap

    def timed_fill(self, fill_for):
        def timed_fill_for(source_path):
            fill, publication = fill_for(source_path), getattr(self.local, "publication", None)

            def timed(destination, check, paced_check):
                record = {"started_at": time.monotonic(), "wal_bytes_at_start": self.wal_bytes(),
                          "log_at_start": wal_log(self.store_path)}
                if publication is not None:
                    publication["fills"].append(record)
                try:
                    return fill(destination, check, paced_check)
                except BaseException as error:
                    record["stopped_by"] = outcome(error)
                    raise
                finally:
                    record["finished_at"], record["wal_bytes_at_end"] = time.monotonic(), self.wal_bytes()
                    record["log_at_end"] = wal_log(self.store_path)
            return timed
        return timed_fill_for

    def hold(self, timing):
        # The store thread runs a request's work in the caller's context, so this names the request
        # on any thread. The create's step identity extends the call's own.
        request = writer_lease.active_mutation_request_id()
        with self.lock:
            self.holds.append({
                "released_at": time.monotonic(), "ms": timing["hold_ms"], "operation": timing["operation"],
                "holder_kind": timing["holder_kind"], "thread": threading.current_thread().name,
                "this_create": request is not None and any(map(request.startswith, self.request_ids)),
            })

    def wal_bytes(self):
        try:
            return self.wal_path.stat().st_size
        except FileNotFoundError:
            return None

    def sample(self, stop):
        """Sample the log's size and header and the frames that a snapshot kept the store thread from copying."""
        while not stop.wait(SAMPLE_SECONDS):
            reading = (time.monotonic(), self.wal_bytes(), self.cell.server._wal_pending, wal_log(self.store_path))
            with self.lock:
                self.wal.append(reading)

    def store_rows(self, sql, *parameters):
        with closing(connection.open_reader(connection.store_path(self.cell.root))) as reader:
            return reader.execute(sql, parameters).fetchall()

    def served(self):
        return self.collection_id in routed(self.cell.root) and authority.PENDING_CREATE not in store_meta(self.cell.root)

    def run(self, stop):
        stop.wait(self.cell.seconds / 4)  # the readers, the saver and the job run first
        before = {row[0] for row in self.store_rows("SELECT collection_id FROM collections")}
        self.first_attempt_at = time.monotonic()
        while True:
            self.request_ids.append(str(uuid.uuid4()))
            self.started_at, self.reply, self.error = time.monotonic(), None, None
            try:
                self.reply = call(self.cell.root, "record_memory", action="append", collection=self.title,
                                  item={"title": "First row", "count": 1}, why="drill create",
                                  new_collection={"natural_key": ["title"]}, mutation_request_id=self.request_ids[-1])
            except Exception as error:  # noqa: BLE001 - every outcome is a measurement
                self.error = error
            self.answered_at = time.monotonic()
            details = getattr(self.error, "details", None) or {}
            if not (details.get("committed") is False and details.get("status") == "retryable") or (
                    self.answered_at - self.first_attempt_at >= self.wait_seconds):
                break
            self.refusals[outcome(self.error)] += 1
            time.sleep(RETRY_SECONDS)
        made = {row[0] for row in self.store_rows("SELECT collection_id FROM collections")} - before
        self.collection_id = next(iter(made), None)
        self.waited_until = self.answered_at
        if self.collection_id is None:
            return  # refused before its commit: no collection waits to be served
        while self.waited_until - self.answered_at < self.wait_seconds:
            if self.served():
                self.served_at = self.waited_until
                break
            time.sleep(SAMPLE_SECONDS)
            self.waited_until = time.monotonic()
        self.first_rows = self.store_rows(
            "SELECT COUNT(*) FROM items WHERE collection_id = ?", self.collection_id)[0][0]

    def copy_summary(self, fill, saves):
        """One snapshot copy: its lifetime, the log's growth meanwhile and the saves that committed inside it.

        The log's growth is the frames written during the copy (``frames_written``): the rate that the disk budget
        multiplies by a snapshot's lifetime. The log file's bytes show the disk that it took meanwhile.
        """
        start, end = fill["started_at"], fill.get("finished_at")
        if end is None:
            return {"status": "still_running"}
        with self.lock:
            samples = [sample for sample in self.wal if start <= sample[0] <= end]
        logs = [fill["log_at_start"], *(log for *_, log in samples), fill["log_at_end"]]
        frames = frames_written(logs)
        written = None if frames is None else frames * next(log[1] for log in logs if log is not None)
        # A log file that does not exist takes no disk.
        sizes = [size or 0 for size in (fill["wal_bytes_at_start"], *(sample[1] for sample in samples),
                                        fill["wal_bytes_at_end"])]
        seconds = end - start
        return {
            "snapshot_seconds": seconds, "stopped_by": fill.get("stopped_by"),
            "wal_frames_written": frames, "wal_written_bytes": written,
            "wal_written_bytes_per_second": written / seconds if written is not None and seconds > 0 else None,
            "wal_file_bytes_at_start": sizes[0], "wal_file_bytes_peak": max(sizes),
            "wal_file_growth_bytes": max(sizes) - sizes[0],
            # Sampled every SAMPLE_SECONDS, so a copy shorter than that may show none.
            "wal_frames_held_peak": max((sample[2] for sample in samples), default=None),
            "saves_started_and_committed_inside": sum(
                save["outcome"] == "committed" and start <= save["started_at"] and save["finished_at"] <= end
                for save in saves),
        }

    def publication_summary(self, record, create_seq, saves):
        """One publication: its time against the deadline that the code gave it, and the copies it made."""
        seconds = record["finished_at"] - record["started_at"] if "finished_at" in record else None
        ceiling = record["ceiling_seconds"]
        return {
            "function": record["function"], "thread": record["thread"],
            "started_after_request_seconds": record["started_at"] - self.started_at,
            "seconds": seconds, "ceiling_seconds": ceiling,
            "share_of_ceiling": seconds / ceiling if seconds is not None and ceiling > 0 else None,
            "outcome": record.get("outcome"), "stopped": record.get("stopped"),
            "covers_create": (None if record.get("commit_seq") is None or create_seq is None
                              else record["commit_seq"] >= create_seq),
            "snapshot_copies": [self.copy_summary(fill, saves) for fill in record["fills"]],
        }

    def summary(self, saves):
        if self.started_at is None:
            return {"status": "not_started"}
        start, end = self.first_attempt_at, self.served_at or self.waited_until
        create_seq = None
        if self.collection_id is not None:
            found = self.store_rows("SELECT t.commit_seq FROM collections c JOIN txns t ON t.txn_id = c.created_txn "
                                    "WHERE c.collection_id = ?", self.collection_id)
            create_seq = found[0][0] if found else None
        with self.lock:
            publications = [dict(record) for record in self.publications
                            if record["started_at"] <= end and record.get("finished_at", end) >= start]
            holds = [hold for hold in self.holds
                     if hold["released_at"] >= start and hold["released_at"] - hold["ms"] / 1000 <= end]
        # A publication that copies nothing (another one runs, or the replica is current) only adds noise.
        copies = [record for record in publications if record["fills"] or record["function"] == "publish_replica"]
        timeout = self.cell.manager._mutation_timeout_seconds
        reply = self.reply or {}
        return {
            "request_id": self.request_ids[-1],
            # The last attempt's own time; the refused attempts before it and their codes follow.
            "request_ms": (self.answered_at - self.started_at) * 1000,
            "attempts_refused_before_commit": dict(self.refusals),
            "seconds_from_first_attempt_to_answer": self.answered_at - start,
            # "confirmed" when the call returned; otherwise the code it raised, such as the uncertain acknowledgement.
            "answer": "confirmed" if self.error is None else outcome(self.error),
            "answer_message": None if self.error is None else str(self.error)[:240],
            "reply_outcome": reply.get("outcome"),
            "created_collection_status": (reply.get("created_collection") or {}).get("status"),
            "collection_committed": self.collection_id is not None,
            "first_rows_stored": self.first_rows,
            "served": self.served_at is not None,
            "served_seconds_after_answer": None if self.served_at is None else self.served_at - self.answered_at,
            "wait_limit_seconds": self.wait_seconds,
            "named_copy_ceiling_seconds": getattr(runtime, "PUBLISH_CEILING_SECONDS", None),
            "copies": [self.publication_summary(record, create_seq, saves) for record in copies],
            "publication_attempts_without_copy": len(publications) - len(copies),
            "saves_committed_during_create": sum(save["outcome"] == "committed" and start <= save["finished_at"] <= end
                                                 for save in saves),
            "mutation_timeout_seconds": timeout,
            "longest_hold_of_this_create_ms": max((hold["ms"] for hold in holds if hold["this_create"]), default=None),
            "longest_hold_ms": max((hold["ms"] for hold in holds), default=None),
            "holds_at_or_over_mutation_timeout": sum(hold["ms"] >= timeout * 1000 for hold in holds),
            "longest_holds": [{
                "ms": hold["ms"], "operation": hold["operation"], "holder_kind": hold["holder_kind"],
                "thread": hold["thread"], "this_create": hold["this_create"],
                "after_answer": hold["released_at"] - hold["ms"] / 1000 >= self.answered_at,
            } for hold in sorted(holds, key=lambda hold: hold["ms"], reverse=True)[:5]],
        }


class Cell:
    """One timed cell: the clients, the saver and the maintenance job, and what each recorded."""

    def __init__(self, service, rows, *, contended, readers, seconds, clients, saves_per_second, create=None,
                 create_wait_seconds=0.0):
        self.root, self.server = service.root, runtime._server(service.root)
        self.manager = service.manager
        self.rows, self.contended, self.readers = rows, contended, readers
        self.seconds, self.clients, self.rate = seconds, clients, saves_per_second
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.reads, self.saves, self.units = [], [], []
        self.policy_changed_at = None
        self.wal_frames_held = 0  # the most frames that a snapshot kept the store thread from copying
        self.coordinator_gets = []  # seconds each passive coordinator read held the one slot that they share
        self.refusal_examples = {}  # the first message of each refusal code, so a count can be read as a cause
        self.probe = None if create is None else CreateProbe(self, create, create_wait_seconds)

    def queries(self, principal):
        """The reads one client rotates through, by kind."""
        if principal is RESTRICTED:
            # A restricted caller's safe projection offers neither `title` nor `count`.
            return {"page": dict(action="query", collection=CID, columns=["record_id"], limit=100)}
        return {
            "page": dict(action="query", collection=CID, columns=["title"], limit=100,
                         filters=[{"column": "count", "op": "gte", "value": max(0, self.rows - 90)}]),
            "sql": dict(action="query", query={
                "version": 1, "execution_profile": "analytics" if self.rows > 5000 else "interactive",
                "sql": f'SELECT title FROM "ref:{CID}" WHERE count >= {max(0, self.rows - 90)} LIMIT 100',
            }),
            "title": dict(action="find_title", title="Lead"),
            "inspect": dict(action="inspect", collection=LINKED),
        }

    def read(self, principal, kind, arguments):
        started = time.monotonic()
        reply, error, spans = traced(lambda: call_as(self.root, principal, arguments))
        if error is not None:
            code, returned = outcome(error), None
        elif reply.get("coverage") == "unavailable":
            # Title lookup reports failure as a normal reply with a fixed diagnostics schema.
            code, returned = reply.get("diagnostics", {}).get("code") or "unavailable", None
        else:
            code, returned = "ok", len(reply.get("rows", reply.get("matches", ())))
        phases = [(span["name"].split("@", 1)[0], span) for span in spans]
        gate_wait = next((span["ms"] for name, span in phases if name == "store.reader_wait"), None)
        beside = [span.get("fields", {}) for name, span in phases if name == "store.read_beside"]
        # A fallback records both spans. The read reached the queue route if its store call says so.
        if any(span.get("fields", {}).get("read") for name, span in phases if name == "store.call"):
            route = "queue"
        elif any(fields.get("served") for fields in beside):
            route = "snapshot"
        elif any(fields.get("refused") for fields in beside):
            route = "snapshot_refused"
        else:
            route = "unobserved"
        with self.lock:
            self.reads.append({
                "client": "restricted" if principal is RESTRICTED else "owner", "kind": kind,
                "ms": (time.monotonic() - started) * 1000, "outcome": code, "rows": returned,
                "gate_wait_ms": gate_wait,
                "read_again": sum(span["count"] for name, span in phases
                                  if name.startswith("store.read_again.")),
                "route": route,
                "exits": sorted(name.removeprefix("store.read_exit.") for name, _ in phases
                                if name.startswith("store.read_exit.")),
                "after_policy_change": self.policy_changed_at is not None,
            })
            if code != "ok":
                self.refusal_examples.setdefault(code, str(error or reply.get("summary", code))[:240])

    def client(self, principal):
        for kind, arguments in itertools.cycle(self.queries(principal).items()):
            if self.stop.is_set():
                return
            self.read(principal, kind, arguments)

    def saver(self):
        interval, next_at, number = 1 / self.rate, time.monotonic(), 0
        while not self.stop.is_set():
            number += 1
            # A save into the page's collection would grow it past its stated size, and past the Records row
            # allowance at the largest size. The linked collection moves a commit under both reads that read again.
            started = time.monotonic()
            try:
                reply = call(self.root, "record_memory", action="append", collection=LINKED, why="drill save",
                             item={"title": f"Drill save {id(self)}-{number}"})
                code = reply["outcome"]
            except Exception as error:  # noqa: BLE001 - every outcome is a measurement
                code = outcome(error)
            finished = time.monotonic()
            with self.lock:
                self.saves.append({"ms": (finished - started) * 1000, "outcome": code, "started_at": started,
                                   "finished_at": finished, "collection": LINKED})
                self.wal_frames_held = max(self.wal_frames_held, self.server._wal_pending)
            next_at += interval
            self.stop.wait(max(0.0, next_at - time.monotonic()))

    def job(self):
        """Units back to back: most short, every fifth one longer than the mutation timeout."""
        longer = self.manager._mutation_timeout_seconds * 1.5
        number = 0
        while not self.stop.is_set():
            number += 1
            length = longer if number % 5 == 0 else 0.05
            try:
                self.server.call(lambda length=length: time.sleep(length), wake_maintenance=False)
            except Exception as error:  # noqa: BLE001 - a unit the service refused is a measurement
                with self.lock:
                    self.units.append({"refused": outcome(error)})
                continue
            with self.lock:
                self.units.append({"seconds": length})

    def timed_coordinator_reads(self):
        """Time each passive GET to the coordinator: it holds the sole slot that every read's samples share."""
        from evermatter import writer_lease

        read_json = writer_lease.LeaseCoordinatorClient._read_json
        cell = self

        def timed(client, request):
            started = time.monotonic()
            try:
                return read_json(client, request)
            finally:
                if request.get_method() == "GET":
                    with cell.lock:
                        cell.coordinator_gets.append(time.monotonic() - started)

        return mock.patch.object(writer_lease.LeaseCoordinatorClient, "_read_json", timed)

    def run(self):
        with self.timed_coordinator_reads(), (nullcontext() if self.probe is None else self.probe.patches()):
            self._run()

    def _run(self):
        # The owner clients share release authority but each has its own reader-gate identity.
        principals = []
        if self.readers:
            principals = [
                replace(OWNER, client_binding=ClientBinding("https://issuer.invalid", f"drill-owner-{i}"))
                for i in range(self.clients - 1)
            ]
            principals.append(RESTRICTED)
        threads = [threading.Thread(target=self.client, args=(principal,)) for principal in principals]
        if self.contended:
            threads += [threading.Thread(target=self.saver), threading.Thread(target=self.job)]
        creator = None
        if self.probe is not None:
            creator = threading.Thread(target=self.probe.run, args=(self.stop,))
            threads += [creator, threading.Thread(target=self.probe.sample, args=(self.stop,))]
        self.started_at = time.monotonic()
        for thread in threads:
            thread.start()
        try:
            self.stop.wait(self.seconds / 2)
            if self.contended and self.probe is None:
                # A policy change lands mid-cell: an Access exclusion that names nothing the reads touch.
                # Mark the change first, so no read counted before it can have seen the exclusion.
                self.policy_changed_at = time.monotonic()
                access.access_config_path(self.root).write_text("excluded: ['Unrelated/**']\n", encoding="utf-8")
            self.stop.wait(self.seconds / 2)
            if creator is not None:
                # The load goes on until the store serves the new collection, so its copy and cutover run under it.
                creator.join()
        finally:
            self.stopped_at = time.monotonic()
            self.stop.set()
            for thread in threads:
                thread.join(timeout=self.seconds + 120)
            access.access_config_path(self.root).unlink(missing_ok=True)

    def summary(self):
        def latency(kind):
            """Percentiles over the reads of one kind that answered."""
            times = [read["ms"] for read in self.reads if read["outcome"] == "ok" and read["kind"] == kind]
            return {"p50": percentile(times, 0.5), "p95": percentile(times, 0.95),
                    "max": max(times, default=None), "samples": len(times)}

        def save_rate(start, end):
            """Count saves acknowledged as committed during this window, in all and per collection. The paged
            collection takes no saves, so its rate is zero by construction; it stays in the report beside the
            linked collection's, so each read kind's refusals read against the rate on its own collection."""
            seconds = end - start
            committed = Counter(save["collection"] for save in self.saves
                                if save["outcome"] == "committed" and start <= save["finished_at"] < end)
            return {
                "seconds": seconds, "committed": committed.total(),
                "committed_per_second": committed.total() / seconds,
                "by_collection": {collection: {
                    "committed": committed[collection], "committed_per_second": committed[collection] / seconds,
                } for collection in (CID, LINKED)},
            }

        def routes_by_client(reads):
            """Count the reads of each client by route."""
            return {client: dict(Counter(read["route"] for read in reads
                                         if read["client"] == client))
                    for client in sorted({read["client"] for read in reads})}

        save_rates = {"cell": save_rate(self.started_at, self.stopped_at)}
        routes = {"cell": routes_by_client(self.reads)}
        if self.policy_changed_at is not None:
            save_rates["before_policy_change"] = save_rate(self.started_at, self.policy_changed_at)
            save_rates["after_policy_change"] = save_rate(self.policy_changed_at, self.stopped_at)
            routes["before_policy_change"] = routes_by_client(
                [read for read in self.reads if not read["after_policy_change"]])
            routes["after_policy_change"] = routes_by_client(
                [read for read in self.reads if read["after_policy_change"]])
        exits = Counter(exit for read in self.reads if read["route"] == "queue" for exit in read["exits"] or ["none"])
        return {
            "rows": self.rows, "cell": "create" if self.probe else "contended" if self.contended else "idle",
            "arm": "readers" if self.readers else "no readers", "seconds": self.seconds,
            "reads": len(self.reads), "reads_by_outcome": dict(Counter(read["outcome"] for read in self.reads)),
            # The refusal-code bar includes every observed route.
            "reads_refused_collection_store_busy": sum(read["outcome"] == "COLLECTION_STORE_BUSY" for read in self.reads),
            "reads_by_route": dict(Counter(read["route"] for read in self.reads)),
            # Task 2.4 reads the owner's row before the policy change. From the change on, the
            # Access exclusion sends every read to the queue route, the owner's included, until
            # task 4.2.
            "reads_by_client_and_route": routes,
            "queued_reads_by_exit_reason": dict(exits),
            "queued_reads_by_exit_reason_after_policy_change": dict(Counter(
                exit for read in self.reads if read["route"] == "queue" and read["after_policy_change"]
                for exit in read["exits"] or ["none"])),
            "query_release_changed": sum(read["outcome"] == "QUERY_RELEASE_CHANGED" for read in self.reads),
            # A commit on another collection refuses nothing, and a commit on the read's own collection makes it
            # read again until its deadline. Interpret the refusal share at the measured commit rate.
            "query_release_changed_share": (sum(read["outcome"] == "QUERY_RELEASE_CHANGED" for read in self.reads)
                                            / len(self.reads) if self.reads else None),
            "reads_that_read_again": sum(read["read_again"] > 0 for read in self.reads),
            "read_again_tries": sum(read["read_again"] for read in self.reads),
            # Only the kinds whose sessions compare commits can read again; a page read that shows zero here
            # measures nothing about the bar.
            "reads_by_kind": {kind: {
                "reads": len(group), "outcomes": dict(Counter(read["outcome"] for read in group)),
                "reads_that_read_again": sum(read["read_again"] > 0 for read in group),
                "read_again_tries": sum(read["read_again"] for read in group),
            } for kind in sorted({read["kind"] for read in self.reads})
                for group in [[read for read in self.reads if read["kind"] == kind]]},
            "query_busy": sum(read["outcome"] == "QUERY_BUSY" for read in self.reads),
            "refusal_examples": self.refusal_examples,
            # The page reads alone: a title or inspect read has its own cost and would blur the page's bar.
            "filtered_page_ms": latency("page"),
            "read_ms_by_kind": {kind: latency(kind) for kind in sorted({read["kind"] for read in self.reads})},
            "saves": len(self.saves), "saves_by_outcome": dict(Counter(save["outcome"] for save in self.saves)),
            "target_saves_per_second": self.rate if self.contended else 0,
            "acknowledged_commit_rates": save_rates,
            "save_ms": {"p50": percentile([s["ms"] for s in self.saves], 0.5),
                        "p95": percentile([s["ms"] for s in self.saves], 0.95)},
            "units": len(self.units), "units_refused": sum("refused" in unit for unit in self.units),
            "reader_gate_wait_ms_p95": percentile(
                [read["gate_wait_ms"] for read in self.reads if read["gate_wait_ms"] is not None], 0.95),
            "wal_frames_held_by_snapshots": self.wal_frames_held,
            # The sole slot that passive coordinator reads share caps the reads per second that any number of
            # clients can complete: one second over (reads' GETs per read x seconds per GET). Counts come from
            # the same instrument as the cell's reads; a transport that serialises requests adds its own wait.
            "coordinator_gets": len(self.coordinator_gets),
            "coordinator_get_ms_mean": (statistics.fmean(self.coordinator_gets) * 1000
                                        if self.coordinator_gets else None),
            "coordinator_gets_per_read": len(self.coordinator_gets) / len(self.reads) if self.reads else None,
            "sourced_append_refusals": {**NOT_MEASURED, "reason": "the cell saves no sourced append"},
            **({} if self.probe is None else {"create": self.probe.summary(self.saves)}),
        }


def call_as(root, principal, arguments):
    from evermatter import commands, writer_lease

    command = next(command for command in commands.product_commands_for("mcp") if command.name == "record_memory")
    with request_scope(principal):
        return writer_lease.invoke_command(command, root, **arguments)


def serialised_coordinator(monkeypatch):
    """Let several reader threads reach the fixture's coordinator, whose test transport takes one request at a time.

    Without it a concurrent status call fails inside the transport, and the drill would count that as a refusal.
    """
    import urllib.request

    transport, lock = urllib.request.urlopen, threading.Lock()

    def urlopen(request, timeout):
        with lock:
            return transport(request, timeout)

    monkeypatch.setattr("urllib.request.urlopen", urlopen)


@pytest.mark.query_deadline
def test_records_contention_drill(service, monkeypatch, tmp_path):  # noqa: F811
    serialised_coordinator(monkeypatch)
    config = tmp_path / "drill-config.json"
    config.write_text(json.dumps({"collections": {"sql_queries": True}}))
    monkeypatch.setenv("EVERMATTER_CONFIG_PATH", str(config))
    report_path = Path(os.environ["EVERMATTER_RECORDS_DRILL_REPORT"])
    sizes = [int(size) for size in os.environ.get("EVERMATTER_RECORDS_DRILL_ROWS", "5000,100000").split(",")]
    options = dict(seconds=setting("SECONDS", 60.0), clients=setting("CLIENTS", 8),
                   saves_per_second=setting("SAVES_PER_SECOND", 2.4))
    repeats = setting("REPEATS", 3)
    report = {"sizes": sizes, "options": options, "repeats": repeats, "cells": [], "paired_save_latency": {}}
    a_collection_with_a_link(service.root)
    a_collection_with_title_lookup(service.root)
    have = 1  # the fixture's first row
    for rows in sizes:
        loading = time.monotonic()
        load_rows(service.root, have, rows)
        have = rows
        report["cells"].append({"rows": rows, "cell": "load", "seconds": time.monotonic() - loading})
        paired = []
        for _ in range(repeats):
            arms = []
            for readers in (True, False):  # interleaved, so a load swing reaches both arms alike
                cell = Cell(service, rows, contended=True, readers=readers, **options)
                cell.run()
                report["cells"].append(cell.summary())
                arms.append([save["ms"] for save in cell.saves])
            paired.append(tuple(arms))
        report["paired_save_latency"][str(rows)] = paired_interval(paired)
        for _ in range(repeats):
            idle = Cell(service, rows, contended=False, readers=True, **options)
            idle.run()
            report["cells"].append(idle.summary())
        # Last, so the cells above stay comparable with runs from before this cell existed.
        for number in range(repeats):
            cell = Cell(service, rows, contended=True, readers=True, create=f"Drill create {rows} {number + 1}",
                        # The drill's own bound on the wait for the new collection, not the code's copy ceiling.
                        create_wait_seconds=setting("CREATE_WAIT_SECONDS", 600.0), **options)
            cell.run()
            report["cells"].append(cell.summary())
        report_path.write_text(json.dumps(report, indent=2, default=str))
    assert report["cells"], "the drill measured nothing"
    # The stop publishes the final large replica. A larger mutation allowance would also change the timed job.
    report["stop"] = timed_stop(service, have, deadline_seconds=120)
    report_path.write_text(json.dumps(report, indent=2, default=str))
