"""The listing cache fills and compares in each server process, and turns itself off where folder times lie
(OpenSpec drop-store-mode-tree-walks, tasks 1.3, 1.5, 3.1 to 3.4, in the release where no state serves a read).

A test drives the cache as a server process does: `listing_cache.serve` starts its guard, a store-mode corpus
read or a store sweep fills and compares it, and `listing_cache.settle` waits for the guard's background
thread. A filesystem whose folder times never move, or that reports another device, is modelled by the
results that `os.stat` and `os.lstat` return, which are the calls that the walks and the probe key folders by.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import corpus_walk_fixture as fixture
import pytest
from corpus_walk_fixture import KB
from test_corpus_walks import expected, expected_kb_order, expected_page_census
from test_managed_collections_migration import coordinator_url  # noqa: F401
from test_vault_store_graph_readers import record_store_reads
from test_vault_store_importer import StoreThread
from test_vault_store_migration import migrate_apply, vault  # noqa: F401

from evermatter import __main__ as cli
from evermatter import (
    file_watcher,
    find_corpus,
    kbdir,
    listing_cache,
    mode,
    state_paths,
    working_set_index,
)
from evermatter import layout as layout_module
from evermatter import vault as vault_module
from evermatter.governance import artifact_census
from evermatter.kbdir import managed_root
from evermatter.vault_store import importer, projector
from evermatter.vault_store import mode as store_mode
from evermatter.vault_store import read as store_read

pytestmark = pytest.mark.timeout(600)

#: A racy window that a test outwaits in a moment, so that no folder is racy by accident of the test's speed.
RACY_NS = 50_000_000
#: A folder time from long ago, as a filesystem whose folder times never move reports it.
LONG_AGO_NS = 1_000_000_000 * 10**9
NOTES = f"{KB}/Notes"


@pytest.fixture(autouse=True)
def short_racy_window(monkeypatch):
    monkeypatch.setattr(listing_cache, "_CENSUS_RACY_NS", RACY_NS)


def outwait_racy_window():
    time.sleep(3 * RACY_NS / 1e9)


@pytest.fixture
def stored(vault):  # noqa: F811
    """The migration suite's vault in store mode."""
    assert migrate_apply(vault) == 0
    return vault


@pytest.fixture
def store_thread(stored, monkeypatch):
    """The store's writer thread, which takes the cache's record writes as the service's store thread does."""
    thread = StoreThread(stored)
    monkeypatch.setattr(projector, "store_thread_runner", lambda _root, **_options: thread.run)
    yield thread
    listing_cache.settle()
    thread.close()


class _Reported:
    """A stat result with some fields replaced, as the filesystem under test reports them."""

    def __init__(self, real, **fields):
        self._real, self._fields = real, fields

    def __getattr__(self, name):
        fields = self.__dict__["_fields"]
        return fields[name] if name in fields else getattr(self.__dict__["_real"], name)


def report_stats(patch, reported):
    """Make `os.stat` and `os.lstat` answer `reported(path, real result)` for every path."""
    for name in ("stat", "lstat"):
        real = getattr(os, name)

        def call(path, *arguments, _real=real, **keywords):
            found = _real(path, *arguments, **keywords)
            return reported(path if isinstance(path, int) else os.fsdecode(os.fspath(path)), found)

        patch.setattr(os, name, call)


def never_moving_folder_times(patch):
    """A filesystem on which no folder's times move: each folder reports the same old times."""
    report_stats(patch, lambda _path, real: _Reported(
        real, st_mtime_ns=LONG_AGO_NS, st_ctime_ns=LONG_AGO_NS,
    ) if stat.S_ISDIR(real.st_mode) else real)


def freeze(patch, *folders: Path):
    """Keep each folder's times where they are now, whatever happens in it."""
    held = {os.fspath(folder): os.lstat(folder) for folder in folders}
    report_stats(patch, lambda path, real: real if path not in held else _Reported(
        real, st_mtime_ns=held[path].st_mtime_ns, st_ctime_ns=held[path].st_ctime_ns,
    ))


def on_another_device(patch, *paths: Path):
    """Report each path on another device than the one it lies on."""
    moved = {os.fspath(path) for path in paths}
    report_stats(patch, lambda path, real: _Reported(real, st_dev=real.st_dev + 1) if path in moved else real)


def serve(root: Path) -> dict:
    """Start the cache's guard for `root` as a server process does, and wait for its probe."""
    listing_cache.serve(root)
    assert listing_cache.settle()
    return cache_status(root)


def cache_status(root: Path) -> dict:
    """The listing cache line of the store status that this process reports."""
    return store_mode.status(root)["listing_cache"]


def corpus_read(root: Path, below: str = "") -> list[str]:
    """The paths of one store-mode corpus read of the "kb" scope, walking the disk from `below` the managed root."""
    anchor = managed_root(root) / below if below else managed_root(root)
    listed = find_corpus.corpus_paths(root, "kb", lambda **walk: find_corpus.walk_md(anchor, **walk))
    paths = sorted(Path(path).relative_to(root).as_posix() for path in listed)
    assert listing_cache.settle()
    return paths


def sweep(root: Path, thread: StoreThread) -> importer.ImportReport:
    """One store sweep as the service's watcher runs it, with the cache's comparison of each owned folder."""
    reports = []
    sweeping = importer.Importer(root, run=thread.run)
    real = sweeping.sweep
    sweeping.sweep = lambda **options: reports.append(real(**options)) or reports[-1]
    assert file_watcher.FileWatcher(root, importer=sweeping)._sweep_store(seed=False) is True  # noqa: SLF001
    assert listing_cache.settle()
    return reports[0]


def no_probe_target(patch, root: Path) -> None:
    """Put the vault's state folder on another volume than the vault, where the probe may not run."""
    on_another_device(patch, state_paths.vault_state_dir(root))


# --------------------------------------------------------------------------- the probe and the full kind


def listings_twice(root: Path, monkeypatch) -> tuple[dict, int]:
    """`vault_listing`'s answer, and how many folders its second call in a row listed again."""
    outwait_racy_window()
    first = artifact_census.vault_listing(root, KB).listings
    listed = []
    real = listing_cache._list_directory
    monkeypatch.setattr(listing_cache, "_list_directory", lambda path, racy_after: (
        listed.append(path), real(path, racy_after))[1])
    assert artifact_census.vault_listing(root, KB).listings == first
    return dict(first), len(listed)


def test_a_probe_where_folder_times_never_move_turns_the_cache_off_and_off_lists_every_folder(
    stored, monkeypatch
):
    """A cache that trusted such a filesystem would keep a folder's old names; `off` must also stop the census
    and `vault_listing` reusing theirs, and fill nothing."""
    with monkeypatch.context() as patch:
        never_moving_folder_times(patch)
        shown = serve(stored)
    assert (shown["state"], shown["reason"], shown["probe"]["outcome"]) == ("off", "probe failed", "failed")

    assert listing_cache.corpus_reader(stored) is None
    corpus_read(stored)
    assert cache_status(stored)["folders_held"] == "unknown"

    first, listed = listings_twice(stored, monkeypatch)
    assert listed == len(first)


def test_the_full_kind_reuses_its_listings_while_the_cache_is_unproven(stored, monkeypatch):
    """The off switch must not cost the census and `vault_listing` their reuse in the other states."""
    with monkeypatch.context() as patch:
        no_probe_target(patch, stored)
        assert serve(stored)["state"] == "unproven"
    first, listed = listings_twice(stored, monkeypatch)
    assert first and listed == 0


def test_a_vault_whose_state_folder_lies_on_another_volume_stays_unproven_after_whole_comparisons(
    stored, store_thread, monkeypatch
):
    """No probe target means no proof that folder times move; comparisons that see changes with moved keys prove
    nothing either, so the cache never leaves `unproven`."""
    with monkeypatch.context() as patch:
        no_probe_target(patch, stored)
        shown = serve(stored)
    assert (shown["state"], shown["probe"]["outcome"]) == ("unproven", "no target")
    outwait_racy_window()
    sweep(stored, store_thread)
    fixture.write(stored / NOTES / "Tides" / "Gamma.md", "---\ntitle: Gamma\n---\n# Gamma\n\nThe tide clock.\n")
    outwait_racy_window()
    assert sweep(stored, store_thread).imported == [f"{NOTES}/Tides/Gamma.md"]
    shown = cache_status(stored)
    assert shown["state"] == "unproven"
    assert shown["last_whole_comparison"]["outcome"] == "no mismatch"
    assert shown["lease"] == "none"


def test_the_probe_runs_off_the_serving_thread_and_a_cli_process_takes_no_cache(stored, monkeypatch, capsys):
    state = os.fspath(state_paths.vault_state_dir(stored))
    probing = []
    with monkeypatch.context() as patch:
        report_stats(patch, lambda path, real: (
            isinstance(path, str) and path.startswith(state + os.sep)
            and probing.append(threading.current_thread().name), real)[1])
        listing_cache.serve(stored)
        assert listing_cache.settle()
    assert probing
    assert threading.current_thread().name not in probing
    assert cache_status(stored)["state"] == "on"

    listing_cache.clear()  # a CLI process: it never serves
    assert listing_cache.corpus_reader(stored) is None
    capsys.readouterr()
    assert cli._store_mode_main(["status", "--vault", str(stored)]) == 0  # noqa: SLF001 - the CLI's own entry
    shown = json.loads(capsys.readouterr().out)["listing_cache"]
    assert shown["mismatch_record"] == "none"
    assert "take no listing cache" in shown["process"]
    assert "state" not in shown


# --------------------------------------------------------------------------- comparisons and the record


def find_a_mismatch(root: Path, thread: StoreThread, monkeypatch) -> None:
    """Let the probe pass, fill the cache by a sweep, then add a dot-named file to an owned folder whose times
    no longer move, and sweep again."""
    assert serve(root)["state"] == "on"
    outwait_racy_window()
    sweep(root, thread)
    with monkeypatch.context() as patch:
        freeze(patch, root / NOTES)
        fixture.write(root / NOTES / ".tide-log", "high water at noon\n")
        sweep(root, thread)


def test_a_sweep_that_finds_names_changed_under_an_unchanged_key_turns_the_cache_off_and_records_it(
    stored, store_thread, monkeypatch, capsys
):
    pages = corpus_read(stored)
    find_a_mismatch(stored, store_thread, monkeypatch)
    shown = cache_status(stored)
    assert (shown["state"], shown["reason"]) == ("off", "mismatch")
    assert shown["state_changed_at"] <= shown["as_of"]
    record = shown["mismatch_record"]
    assert (record["folder"], record["device"]) == (NOTES, os.stat(stored).st_dev)
    assert listing_cache.corpus_reader(stored) is None
    assert corpus_read(stored) == pages

    listing_cache.clear()  # a CLI process shows the vault's record beside its own statement
    capsys.readouterr()
    assert cli._store_mode_main(["status", "--vault", str(stored)]) == 0  # noqa: SLF001
    shown = json.loads(capsys.readouterr().out)["listing_cache"]
    assert shown["mismatch_record"] == record
    assert "take no listing cache" in shown["process"]


def test_a_later_process_honours_the_record_until_a_probe_passes_on_the_vaults_new_device(
    stored, store_thread, monkeypatch
):
    """A remount or replug changes the device number on exactly the mounts that the record protects, so a new
    device alone never clears it; a passing probe there does."""
    find_a_mismatch(stored, store_thread, monkeypatch)
    record = cache_status(stored)["mismatch_record"]

    listing_cache.clear()  # the next server process
    shown = serve(stored)
    assert (shown["state"], shown["reason"], shown["probe"]["outcome"]) == ("off", "mismatch record", "passed")
    assert listing_cache.sweep_comparison(stored) is None  # so no whole comparison can turn it on

    with monkeypatch.context() as patch:
        on_another_device(patch, stored)  # the vault moved; its state folder did not
        listing_cache.clear()
        shown = serve(stored)
    assert (shown["state"], shown["probe"]["outcome"]) == ("off", "no target")
    assert shown["mismatch_record"] == record

    with monkeypatch.context() as patch:
        on_another_device(patch, stored, state_paths.vault_state_dir(stored))  # both on the new volume
        listing_cache.clear()
        shown = serve(stored)
    assert (shown["state"], shown["probe"]["outcome"], shown["mismatch_record"]) == ("on", "passed", "none")


def test_a_mismatch_that_a_read_finds_in_unproven_turns_the_cache_off_on_the_guard_thread(
    stored, store_thread, monkeypatch
):
    """A read never writes state on the request thread, and it lists as today."""
    writers = []
    monkeypatch.setattr(projector, "store_thread_runner", lambda _root, **_options: lambda work: (
        writers.append(threading.current_thread().name), store_thread.run(work))[1])
    with monkeypatch.context() as patch:
        no_probe_target(patch, stored)
        assert serve(stored)["state"] == "unproven"
    outwait_racy_window()
    pages = corpus_read(stored)
    with monkeypatch.context() as patch:
        freeze(patch, stored / NOTES)
        fixture.write(stored / NOTES / ".tide-log", "high water at noon\n")
        assert corpus_read(stored) == pages
    shown = cache_status(stored)
    assert (shown["state"], shown["reason"]) == ("off", "mismatch")
    assert shown["mismatch_record"]["folder"] == NOTES
    assert writers and threading.current_thread().name not in writers


def test_a_sweep_settles_what_it_settled_while_it_compares(stored, store_thread):
    """The comparison only hears of the sweep's listings: what the sweep imports and reports stays as it was."""
    def stored_pages():
        with store_read.snapshot(stored) as view:
            return {meta.path for meta in view.pages()}

    assert serve(stored)["state"] == "on"
    plain = importer.Importer(stored, run=store_thread.run).sweep()
    compared = sweep(stored, store_thread)
    assert dataclasses.replace(compared, corpus_seconds=0.0) == dataclasses.replace(plain, corpus_seconds=0.0)
    assert cache_status(stored)["folders_held"] > 0

    gamma = f"{NOTES}/Gamma.md"
    fixture.write(stored / gamma, "---\ntitle: Gamma\n---\n# Gamma\n\nThe tide clock.\n")
    report = sweep(stored, store_thread)
    assert (report.imported, report.held, report.removed) == ([gamma], [], [])
    assert gamma in stored_pages()


# --------------------------------------------------------------------------- the lease and the comparing child


def test_only_a_whole_comparison_renews_the_lease_and_each_find_still_lists_every_owned_folder(
    stored, store_thread, monkeypatch
):
    """No state serves a corpus listing in this release, so a repeated find lists what it listed before. A find
    never enters the schema folder, which the store owns, so it is no whole comparison; a sweep is one."""
    assert serve(stored)["state"] == "on"
    outwait_racy_window()
    runs, misses = [], []
    for _ in range(2):
        with record_store_reads(stored, monkeypatch, page_paths=set()) as events:
            pages = corpus_read(stored)
        runs.append((pages, sorted(events["listings"])))
        misses.append(cache_status(stored)["misses"])
    assert runs[0] == runs[1]
    assert misses[1] == 2 * misses[0] > 0
    shown = cache_status(stored)
    assert (shown["hits"], shown["last_whole_comparison"], shown["lease"]) == (0, "unknown", "unknown")

    sweep(stored, store_thread)
    shown = cache_status(stored)
    assert shown["last_whole_comparison"]["outcome"] == "no mismatch"
    assert shown["lease"]["holds"] is True and shown["lease"]["until"] >= shown["as_of"]
    assert shown["state"] == "on"


def test_a_comparing_read_runs_in_a_child_once_an_interval_passed_after_a_corpus_read(stored, monkeypatch):
    """With no watcher, the lease follows the vault only through a child's comparing read, and only an `on`
    cache that a read used pays for one: none runs on an idle vault, in `unproven` or in `off`."""
    policy = mode.watcher_policy()
    monkeypatch.setattr(mode, "watcher_policy", lambda: dataclasses.replace(policy, reconcile_interval_seconds=0))
    reports = []
    real = listing_cache.compare_report
    monkeypatch.setattr(listing_cache, "compare_report", lambda guard, report: (
        reports.append(report), real(guard, report))[1])

    def children_after_a_read() -> int:
        corpus_read(stored, below="Notes")  # a read of one folder, which is no whole comparison itself
        assert listing_cache.settle(timeout=180)
        return len(reports)

    with monkeypatch.context() as patch:
        no_probe_target(patch, stored)
        assert serve(stored)["state"] == "unproven"
    assert children_after_a_read() == 0

    listing_cache.clear()
    with monkeypatch.context() as patch:
        never_moving_folder_times(patch)
        assert serve(stored)["state"] == "off"
    assert children_after_a_read() == 0

    listing_cache.clear()
    assert serve(stored)["state"] == "on"
    assert listing_cache.settle() and not reports  # idle: no read, no child
    assert children_after_a_read() == 1
    assert reports[0]["whole"] is True
    assert cache_status(stored)["last_whole_comparison"]["outcome"] == "no mismatch"


# --------------------------------------------------------------------------- the serving rule's keys


def test_an_edit_of_the_unmanaged_entries_makes_every_corpus_entry_stale(stored):
    assert serve(stored)["state"] == "on"
    outwait_racy_window()
    corpus_read(stored)
    folders = [KB, NOTES]
    reader = listing_cache.corpus_reader(stored)
    assert all(reader.fresh(rel, os.lstat(stored / rel)) is not None for rel in folders)
    bound = kbdir.bound()
    kbdir.bind(dataclasses.replace(bound, unmanaged=("Reference",)))
    try:
        reader = listing_cache.corpus_reader(stored)
        assert all(reader.fresh(rel, os.lstat(stored / rel)) is None for rel in folders)
    finally:
        kbdir.bind(bound)


def test_a_folder_on_another_device_than_the_probed_one_is_never_fresh(stored, monkeypatch):
    """The probe proved only its own device: a folder elsewhere that gains an entry without moving its times
    must not read as fresh, though its key still matches."""
    assert serve(stored)["state"] == "on"
    outwait_racy_window()
    with monkeypatch.context() as patch:
        on_another_device(patch, stored / NOTES)
        corpus_read(stored)
        freeze(patch, stored / NOTES)
        fixture.write(stored / NOTES / ".tide-log", "high water at noon\n")
        reader = listing_cache.corpus_reader(stored)
        assert reader.fresh(KB, os.lstat(stored / KB)) is not None
        assert reader.fresh(NOTES, os.lstat(stored / NOTES)) is None


# --------------------------------------------------------------------------- status


def test_status_reads_unknown_until_measured_and_each_process_reports_its_own(stored, monkeypatch):
    monkeypatch.setenv(listing_cache.MAX_ENTRIES_SETTING, "3")
    released = threading.Event()
    root = os.fspath(stored)
    with monkeypatch.context() as patch:
        # The probe's first call waits, so this thread reads the status before any measurement.
        report_stats(patch, lambda path, real: (
            path == root and threading.current_thread() is not threading.main_thread() and released.wait(60), real)[1])
        listing_cache.serve(stored)
        shown = cache_status(stored)
        released.set()
        assert listing_cache.settle()
    assert shown["state"] == "unproven"
    for value in ("probe", "last_whole_comparison", "lease", "folders_held", "entries_held", "cap", "hits", "misses"):
        assert shown[value] == "unknown", value

    corpus_read(stored)
    shown = cache_status(stored)
    assert shown["probe"]["outcome"] == "passed" and shown["probe"]["at"] <= shown["as_of"]
    assert shown["folders_held"] + shown["entries_held"] <= 3
    assert shown["cap"]["state"] == "cap reached" and shown["cap"]["reached_at"] <= shown["as_of"]
    assert shown["hits"] == 0 and shown["misses"] > 0

    # A second server process on the same vault: three reads, counted in its own memory.
    child = subprocess.run(
        [sys.executable, "-c", _OTHER_SERVER, root], capture_output=True, text=True, timeout=300, check=False,
    )
    assert child.returncode == 0, child.stderr
    theirs = json.loads(child.stdout.strip().splitlines()[-1])
    assert theirs["misses"] == 3 * shown["misses"]
    assert cache_status(stored)["misses"] == shown["misses"]


_OTHER_SERVER = """
import os, sys
from pathlib import Path
from evermatter import find_corpus, layout, listing_cache
from evermatter.kbdir import managed_root
root = Path(sys.argv[1])
layout.bind(root)
listing_cache.serve(root)
listing_cache.settle()
for _ in range(3):
    list(find_corpus.corpus_paths(root, "kb", lambda **walk: find_corpus.walk_md(managed_root(root), **walk)))
listing_cache.settle()
import json
print(json.dumps(listing_cache.status(root, None)))
"""


# --------------------------------------------------------------------------- parity and the cap


@contextlib.contextmanager
def serving_without_a_store(root: Path, monkeypatch):
    """Serve the parity vault, which holds no store, as a server process with a probe target on its volume."""
    state_paths.vault_state_dir(root).mkdir(parents=True, exist_ok=True)
    with monkeypatch.context() as patch:
        patch.setattr(store_read, "snapshot", lambda _root: contextlib.nullcontext(fixture._NoStoredPages()))  # noqa: SLF001
        listing_cache.serve(root)
        assert listing_cache.settle()
        yield listing_cache.status(root, None)


def answers(root: Path, monkeypatch) -> dict:
    """Every read that passes the cache, in store mode with no stored page: each one's answer as data."""
    def kb_order(**walk):
        return working_set_index._walk_kb(root, **walk)  # noqa: SLF001 - the KB walk under test

    def rels(paths):
        return [Path(path).relative_to(root).as_posix() for path in paths]

    with monkeypatch.context() as patch:
        patch.setattr(find_corpus, "store_serves", lambda _root: True)
        patch.setattr(store_read, "snapshot", lambda _root: contextlib.nullcontext(fixture._NoStoredPages()))  # noqa: SLF001
        ordered = rels(find_corpus.corpus_paths(root, "kb", kb_order))
        vault_wide = set(rels(find_corpus.corpus_paths(root, "kb", lambda **walk: vault_module.walk_vault_md(root, **walk))))
    paths, sources = fixture.corpus_reads(root, monkeypatch, store=True)
    found = {
        "corpus_paths": paths,
        "corpus_sources": sources,
        "walk_vault_md": vault_wide,
        "_walk_kb": ordered,
        "page census": fixture.page_census(root, monkeypatch, store=True),
        "identity census": fixture.identity_census(root, monkeypatch, store=True),
    }
    assert listing_cache.settle()
    return found


def baseline(layout: str) -> dict:
    """What each read answered before the cache, as `test_corpus_walks` pins it."""
    return {
        "corpus_paths": expected(layout, "m", store=True),
        "corpus_sources": expected(layout, "m", store=True),
        "walk_vault_md": expected(layout, "v", store=True),
        "_walk_kb": expected_kb_order(layout, store=True),
        "page census": expected_page_census(layout, store=True),
        "identity census": expected(layout, "i", store=True),
    }


def uncached(root: Path, monkeypatch) -> dict:
    """The same reads in a process that passes no cache: today's walk of the vault as it is now."""
    with monkeypatch.context() as patch:
        patch.setattr(listing_cache, "corpus_reader", lambda _root: None)
        return answers(root, monkeypatch)


@pytest.fixture(params=fixture.LAYOUTS)
def parity_vault(request, tmp_path, monkeypatch):
    return request.param, fixture.build(tmp_path / "vault", request.param, monkeypatch)


def test_each_read_that_passes_the_cache_answers_as_before_cold_and_warm(parity_vault, monkeypatch):
    """A comparison that changed what a walk yields, or its order, would change every store-mode read."""
    layout, root = parity_vault
    with serving_without_a_store(root, monkeypatch) as shown:
        assert shown["state"] == "on"
        outwait_racy_window()
        assert answers(root, monkeypatch) == baseline(layout)  # cold
        assert answers(root, monkeypatch) == baseline(layout)  # warm
        held = listing_cache.status(root, None)
    assert held["folders_held"] > 0 and held["state"] == "on"


def test_each_read_answers_as_today_after_each_change_and_no_change_reads_as_a_mismatch(parity_vault, monkeypatch):
    """Every change below moves the key of the folder that it changes, or leaves the folder racy; a comparison
    that read one as a mismatch would turn off the cache on every vault."""
    layout, root = parity_vault
    notes = root / fixture.managed_rel(layout, "Notes")
    page = _page_text()

    def after(change: str) -> None:
        outwait_racy_window()
        assert answers(root, monkeypatch) == uncached(root, monkeypatch), change
        shown = listing_cache.status(root, None)
        assert (shown["state"], shown["reason"]) == ("on", None), change

    # The process's layout binding, which a rebind below moves; put back after the test.
    monkeypatch.setattr(kbdir, "_BOUND", kbdir.bound())
    monkeypatch.setattr(layout_module, "_SERVED", layout_module._SERVED)  # noqa: SLF001
    monkeypatch.setattr(layout_module, "_AREAS", layout_module._AREAS)  # noqa: SLF001
    with serving_without_a_store(root, monkeypatch):
        after("cold")
        os.link(root / fixture.managed_rel(layout, "Records/Item.md"), notes / "Deep" / "Item Link.md")
        after("a hard link made in another folder")
        fixture.write(notes / "Fresh" / "Fresh.md", page)
        after("a new subfolder")
        os.rename(notes / "Deep", notes / "Deep Gone")
        after("a renamed subfolder")
        fixture.write(notes / "Spare" / "Spare.md", page)
        os.rename(notes / "Spare", notes / "Deep")
        after("a folder replaced by another at the same path")
        shutil.rmtree(notes / "Deep Gone")
        after("a removed subfolder")
        conflict = notes / fixture.CONFLICT
        conflict.write_text(conflict.read_text(encoding="utf-8").swapcase(), encoding="utf-8")
        after("an edit that keeps a file's size")
        with monkeypatch.context() as patch:
            # A folder that changes twice within one tick of its times: the injected stat reports the same
            # recent times after both changes, so only the racy rule keeps the second change from a mismatch.
            patch.setattr(listing_cache, "_CENSUS_RACY_NS", 5 * 10**9)
            racy, tick = os.fspath(notes / "Fresh"), time.time_ns()
            report_stats(patch, lambda path, real: _Reported(real, st_mtime_ns=tick, st_ctime_ns=tick)
                         if path == racy else real)
            fixture.write(notes / "Fresh" / "First.md", page)
            after("a racy folder's first change")
            fixture.write(notes / "Fresh" / "Second.md", page)
            after("a racy folder's second change within the same tick")
        if layout == fixture.ROOT:
            fixture.write(root / "Top.md", page)
            after("a new top-level file")
            # The record is rewritten in place, so no listed folder's times move.
            (root / "_Schema" / "vault-layout.yaml").write_text(
                "layout: root\nunmanaged: [Scratch, Templates, Top.md]\n", encoding="utf-8")
            after("an edit of the unmanaged entries, before the process rebinds its layout")
            layout_module.bind(root)
            after("an edit of the unmanaged entries, after the process rebinds its layout")


def _page_text() -> str:
    return "---\ntitle: Fresh\ntype: note\n---\n# Fresh\n\nThe lamp room.\n"


def test_at_its_cap_the_cache_admits_no_new_folder_and_the_reads_answer_as_before(parity_vault, monkeypatch):
    layout, root = parity_vault
    monkeypatch.setenv(listing_cache.MAX_ENTRIES_SETTING, "6")
    with serving_without_a_store(root, monkeypatch):
        outwait_racy_window()
        assert answers(root, monkeypatch) == baseline(layout)
        held = listing_cache.status(root, None)
        assert answers(root, monkeypatch) == baseline(layout)
        again = listing_cache.status(root, None)
    assert held["cap"]["state"] == "cap reached"
    assert 0 < held["folders_held"] and held["folders_held"] + held["entries_held"] <= 6
    assert (again["folders_held"], again["entries_held"]) == (held["folders_held"], held["entries_held"])
