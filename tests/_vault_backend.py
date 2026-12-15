"""Run release-boundary fixtures against files and real canonical store rows."""

import tempfile
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

import pytest
from conftest import initialize_vault_state_offline
from test_managed_collections_migration import OPERATOR_SECRET
from test_managed_collections_migration import coordinator_url as coordinator_url
from test_vault_store_migration import OPERATOR, RELEASED, _lease_environment, build_indexes

from evermatter import epistemic_graph, lexstore, memory_refs, state_migration, writer_lease
from evermatter.collection_store import capability, connection, preview, runtime
from evermatter.collection_store.writer import CollectionWriter
from evermatter.governance.principal import library_scope
from evermatter.vault_store import (
    default_migration,
    migrate,
    mode,
    projector,
    read,
    rederive,
    write,
)

_BACKEND = ContextVar("test_vault_backend", default="file")


@pytest.fixture(params=("file", "store"), autouse=True)
def vault_backend(request, monkeypatch):
    token = _BACKEND.set(request.param)
    if request.param == "store":
        url = request.getfixturevalue("coordinator_url")
        for key, value in _lease_environment(request.getfixturevalue("tmp_path"), url).items():
            monkeypatch.setenv(key, value)
    try:
        yield request.param
    finally:
        _BACKEND.reset(token)


@pytest.fixture
def store_backend(tmp_path, monkeypatch, coordinator_url):  # noqa: F811
    """`engage()` puts one test's vault on the canonical store without running the whole module twice.

    `vault_backend` runs every test of a module on both backends. A module that mixes cells that hold one member,
    which a file-mode vault serves, with cells that hold several, which only the store may serve, asks for this
    fixture in the second kind. A test that serves a file-mode cell first and moves it onto the store later engages
    only at the move, because the store's lease settings change how the first cell writes.
    """
    tokens = []

    def engage():
        tokens.append(_BACKEND.set("store"))
        for key, value in _lease_environment(tmp_path, coordinator_url).items():
            monkeypatch.setenv(key, value)

    try:
        yield engage
    finally:
        for token in reversed(tokens):
            _BACKEND.reset(token)


def prepare_vault(root):
    """Activate twin privacy fixtures through production row builders, not production cutover.

    A case builds several independent vaults while one configured runtime and coordinator vault id
    remain bound to another path. Running production cutover here would require replacing that
    process-wide lifecycle between twins, including while earlier twins remain in use.
    This fixture stages real rows but bypasses verification, claim/marker publication, the manifest,
    mode-object registration, audit rows and advice refresh, and inserts the mode row directly.
    Production cutover has separate coverage in test_vault_store_migration and
    test_vault_store_corpus_scans; these fixtures prove disclosure over canonical bytes only.
    """
    if _BACKEND.get() == "file" or mode.store_mode_for_reads(root):
        return
    with library_scope():
        # Migration needs SQL rows even when the case exercises the Python reader.
        with pytest.MonkeyPatch.context() as construction:
            construction.setenv("EVERMATTER_LEXICAL_BACKEND", "fts5")
            assert lexstore.get_store(root).rebuild_atomic()
        if not epistemic_graph.sidecar_path(root).exists():
            epistemic_graph.EpistemicGraphIndex(root).rebuild_all()
        memory_refs.ReferenceIndex(root).rebuild_all()
        with (
            tempfile.TemporaryDirectory() as scratch,
            connection.open_writer(connection.store_path(root), lease_check=lambda: True) as handle,
        ):
            migrate.stage(root, handle.connection, Path(scratch) / "expected.sqlite")
            with handle.transaction() as tx:
                tx.execute(
                    "INSERT INTO store_mode(id, mode, revision, changed_at, release) "
                    "VALUES (1, 'store', 1, '2026-01-01T00:00:00Z', 'test')"
                )
                rederive.record_derived_from_files(tx, 1)
    state_migration.record_vault_store_compatibility(root, authority_check=lambda: True, active=True)


@contextmanager
def serving_store(root, monkeypatch):
    """Move the vault onto the store by the real migration and run the store thread over it, as a service does.

    A write through the product needs a store thread and a coordinator that enrolled the store, which only the real
    migration leaves: `prepare_vault` stages rows that the store thread's snapshot check rejects. A Cloud cell
    refuses the migration command, so the cell flag is off for the migration and back on while the vault is served.
    The fixture owns the thread across a test's requests, so the app's lifespan end must not stop it.
    """
    monkeypatch.setattr(capability, "RELEASED", RELEASED)
    with monkeypatch.context() as migration, library_scope():
        migration.delenv("EVERMATTER_CLOUD_CELL")
        migration.setenv(OPERATOR, OPERATOR_SECRET)
        build_indexes(root)
        default_migration.migrate_new_vault(root, why="shared workspace fixture")
    monkeypatch.setattr(writer_lease, "stop_server_lifecycle", lambda: None)
    manager = writer_lease.start_server_lifecycle()
    server = projection = None
    try:
        deadline = time.monotonic() + 60
        while (server := runtime._SERVERS.get(root.resolve())) is None or server.runtime is None:
            assert time.monotonic() < deadline, "the store thread did not open the store"
            time.sleep(0.05)
        # The projector writes each committed page to its file, which the product's reads and moves go by.
        projection = projector.Projector(root)
        projection.start()
        yield
    finally:
        if projection is not None:
            projection.stop()
        manager.close()
        if server is not None:
            server.thread.join(10)
        writer_lease._MANAGERS.pop(manager.config, None)


def initialize_backend(root):
    if _BACKEND.get() == "store" and not mode.store_mode_for_reads(root):
        root.mkdir(parents=True, exist_ok=True)
        initialize_vault_state_offline(root, source="store read privacy fixture")


@contextmanager
def backend_writer(root):
    """Bind the fixture's writer for governed calls, as the service binds its store writer."""
    if not mode.store_mode_for_reads(root):
        yield
        return
    with connection.open_writer(connection.store_path(root), lease_check=lambda: True) as handle:
        token = preview._BOUND.set((root.resolve(), CollectionWriter(root, handle), False))
        try:
            yield
        finally:
            preview._BOUND.reset(token)


def _commit(root, change):
    """Commit one fixture change to the store that serves the vault.

    While a store thread serves the vault it holds the one writer, so the change goes through the thread's own door.
    """
    server = runtime._SERVERS.get(Path(root).resolve())
    if server is not None and server.runtime is not None:
        projector.store_thread_runner(root)(lambda writer: write.commit(writer, change))
        return
    with backend_writer(root):
        write.commit(preview.bound_writer(root), change)


def write_page(root, rel, body):
    """Commit a fixture edit to the canonical backend when it already serves this vault."""
    if not mode.store_mode_for_reads(root):
        return
    _commit(root, write.StoreChange(write.Origin.GOVERNED, "privacy fixture edit", puts=(write.PagePut(rel, body),)))


def delete_page(root, rel):
    if mode.store_mode_for_reads(root):
        with backend_writer(root):
            write.commit(preview.bound_writer(root), write.StoreChange(
                write.Origin.GOVERNED, "privacy fixture delete", deletes=(write.PageDelete(rel),),
            ))
    (root / rel).unlink()


def page_bytes(root, rel):
    if mode.store_mode_for_reads(root):
        with read.snapshot(root) as view:
            return view.page(rel).body
    return (root / rel).read_bytes()


def page_paths(root, prefix):
    """The pages under `prefix`, from the backend that serves the vault: a page the product wrote to the store has no file."""
    if mode.store_mode_for_reads(root):
        with read.snapshot(root) as view:
            return sorted(meta.path for meta in view.pages(prefix))
    return sorted(path.relative_to(root).as_posix() for path in (root / prefix).rglob("*.md"))


def page_exists(root, rel):
    """Whether the page is there, in the backend that serves the vault."""
    if mode.store_mode_for_reads(root):
        with read.snapshot(root) as view:
            return view.page_meta(rel) is not None
    return (root / rel).is_file()


def put_page(root, rel, body):
    """Plant or change one page where the vault keeps its pages: the store once it serves them, a file before."""
    if mode.store_mode_for_reads(root):
        write_page(root, rel, body)
        return
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_bytes(body)


def remove_page(root, rel):
    """Withdraw one page where the vault keeps its pages: from the store once it serves them, else its file."""
    if mode.store_mode_for_reads(root):
        _commit(root, write.StoreChange(write.Origin.GOVERNED, "fixture withdrawal", deletes=(write.PageDelete(rel),)))
        return
    (root / rel).unlink()
