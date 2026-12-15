"""The namespace key of a workspace member's private memory, and the one grammar that reads it from a path.

govern-workspaces-and-releases, task 2.4. A member's capture with no shared target lands in
`<knowledge base>/<tree>/_Private/<key>/<rest>`. The key is the member's actor id, or `<actor id>~<matter id>` for a
capture made in a work context that holds a walled matter, so one actor's matter memory never mixes with the same
actor's other matters. Every object of the member (pages, collection rows, media, sources and their derived data)
lives under that folder, so one lexical rule decides who owns it, for a path and for a row of the store alike.

The grammar is layout independent: the key is the segment that follows the first `/_Private/` segment at any depth,
ASCII-lowercased, and it must have the shape of an actor id (a canonical UUID), optionally followed by `~` and a
26-character matter id, and then a further segment. Anything else names no namespace. `key_of` is the Python reading
and `sql_key` the SQLite one; the store's partial expression indexes use the SQL one, and a test holds the two in step
on adversarial spellings. Only ASCII lowercasing is used, because SQLite's `lower()` lowercases ASCII alone.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from pathlib import Path

from .. import reserved_paths

#: The reserved directory name that holds namespaces.
SEGMENT = reserved_paths.PRIVATE_NAMESPACE_DIRNAME

# The two separators below are the grammar itself: a closed shape that this module fixes, not vocabulary.
_MATTER_SEPARATOR = "~"
_UUID_GLOB = "[0-9a-f]" * 8 + "-" + ("[0-9a-f]" * 4 + "-") * 3 + "[0-9a-f]" * 12
_MATTER_GLOB = "[0-9a-z]" * 26
_UUID_RE = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_SEGMENT_AT = re.compile(rf"(?:^|/){re.escape(SEGMENT)}/", re.ASCII | re.IGNORECASE)
_KEY = re.compile(rf"({_UUID_RE}(?:{_MATTER_SEPARATOR}[0-9a-z]{{26}})?)/", re.ASCII | re.IGNORECASE)

#: The shortest and longest key, which the SQL shape check reads before it matches a pattern.
_KEY_LENGTHS = (36, 36 + 1 + 26)


def key_of(path: str) -> str | None:
    """The namespace key that `path` lies in, or None for a path that no namespace holds."""
    start = _SEGMENT_AT.search(path)
    if start is None:
        return None
    found = _KEY.match(path, start.end())
    return found.group(1).lower() if found else None


def key_for(actor: str, matter: str | None = None) -> str:
    """The key that a capture by `actor` in a work context holding `matter` is written under."""
    return actor.lower() if matter is None else f"{actor.lower()}{_MATTER_SEPARATOR}{matter.lower()}"


def reader_keys(actor: str, matter: str | None) -> frozenset[str]:
    """Every key that `actor` reads: its own, and its matter's when the work context holds one."""
    own = key_for(actor)
    return frozenset((own,) if matter is None else (own, key_for(actor, matter)))


def actor_of(key: str) -> str:
    """The actor id that a key belongs to."""
    return key.partition(_MATTER_SEPARATOR)[0]


def matter_of(key: str) -> str | None:
    """The matter id that a key extends its actor with, or None for an actor's own key."""
    return key.partition(_MATTER_SEPARATOR)[2] or None


def folder(key: str, parent: str) -> str:
    """The namespace folder of `key` under `parent`, which is `<knowledge base>/<tree>`."""
    return f"{parent.rstrip('/')}/{SEGMENT}/{key}"


def sql_key(column: str) -> str:
    """The SQLite expression that reads the key of the path in `column`, or NULL, as `key_of` does.

    Deterministic built-ins only, so the store's partial index can hold it.
    """
    lowered = f"('/' || lower({column}))"
    rest = f"substr({lowered}, instr({lowered}, '/{SEGMENT.lower()}/') + {len(SEGMENT) + 2})"
    key = f"substr({rest}, 1, instr({rest}, '/') - 1)"
    shape = (f"(length({key}) = {_KEY_LENGTHS[0]} AND {key} GLOB '{_UUID_GLOB}' OR "
             f"length({key}) = {_KEY_LENGTHS[1]} AND {key} GLOB '{_UUID_GLOB}{_MATTER_SEPARATOR}{_MATTER_GLOB}')")
    return f"CASE WHEN instr({lowered}, '/{SEGMENT.lower()}/') > 0 AND {shape} THEN {key} END"


#: The store tables that hold a path in a namespace, with the column that holds it. A collection holds its namespace
#: through its manifest, whether or not its pages are projected yet.
PATH_COLUMNS = (("store_pages", "path"), ("store_binaries", "path"), ("collections", "manifest_path"))


def _sources(conn) -> list[tuple[str, str]]:
    """`PATH_COLUMNS` as a read of `conn` takes them: the page table through its trusted view, the others as they are."""
    from . import trusted_views

    return [(trusted_views.source(conn, table) if table == "store_pages" else table, column)
            for table, column in PATH_COLUMNS]


#: The partial expression indexes that serve a key probe without reading a row that no namespace holds. A store of a
#: workspace with no private memory holds no entry. Idempotent, like the store's other index-only statements.
INDEXES = tuple(
    f"CREATE INDEX IF NOT EXISTS {table}_by_namespace ON {table}({sql_key(column)}) WHERE {sql_key(column)} IS NOT NULL"
    for table, column in PATH_COLUMNS
)


def foreign_key_exists(conn, source: str, own: Iterable[str], column: str = "path") -> bool:
    """Whether `source`, a store table or its trusted view, holds a path in a namespace that no key of `own` reads.

    One probe on the partial index for each gap between the own keys, exclusive of them: below the smallest, between
    two, above the largest. A key's rows come out of the index in key order, so a probe reads at most one row.
    `column` names the path column, which is the one that `INDEXES` indexes for the table.
    """
    expression = sql_key(column)
    keys = sorted(own)
    if not keys:
        return conn.execute(f"SELECT 1 FROM {source} WHERE {expression} IS NOT NULL LIMIT 1").fetchone() is not None
    ranges = [(f"{expression} < ?", (keys[0],))]
    ranges += [(f"{expression} > ? AND {expression} < ?", pair) for pair in zip(keys, keys[1:], strict=False)]
    ranges.append((f"{expression} > ?", (keys[-1],)))
    return any(
        conn.execute(f"SELECT 1 FROM {source} WHERE {where} LIMIT 1", args).fetchone() is not None
        for where, args in ranges
    )


def foreign_namespace_exists(root, own: Iterable[str]) -> bool:
    """Whether the vault holds private memory that none of `own` reads, from the request's snapshot.

    A store-mode vault answers from the store's key index. A vault with no active store answers from its folders. A
    store or a folder that cannot be read says yes: the caller stays restricted.
    """
    from ..collection_store.connection import CollectionStoreError
    from ..vault_store import read as store_read

    try:
        with store_read.snapshot(root) as snap:
            conn = snap.connection
            return any(foreign_key_exists(conn, source, own, column) for source, column in _sources(conn))
    except CollectionStoreError as error:
        if error.code not in (store_read.NOT_ACTIVE, "COLLECTION_STORE_ABSENT"):
            return True
    except Exception:  # noqa: BLE001 - an unreadable store must never read as an empty one
        return True
    return _foreign_folder_exists(root, frozenset(own))


def _foreign_folder_exists(root, own: frozenset[str]) -> bool:
    """`foreign_namespace_exists` for a vault whose pages are files: a namespace folder with a file, by its key.

    A capture creates a namespace folder directly under a tree (`folder`), and nowhere else, so the probe lists the
    trees and the namespace folders and never walks a tree's pages. A folder that holds no file holds no memory.
    """
    from .. import kbdir

    base = Path(root) / kbdir.managed_join("")
    try:
        with os.scandir(base) as trees:
            for tree in trees:
                if not tree.is_dir(follow_symlinks=False):
                    continue
                with os.scandir(tree.path) as entries:
                    holders = [entry for entry in entries
                               if entry.name.lower() == SEGMENT.lower() and entry.is_dir(follow_symlinks=False)]
                for holder in holders:
                    with os.scandir(holder.path) as keyed:
                        for entry in keyed:
                            key = key_of(f"{SEGMENT}/{entry.name}/x")
                            if key is not None and key not in own and _holds_a_file(entry.path):
                                return True
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return False


def _holds_a_file(folder: str) -> bool:
    for _, _, files in os.walk(folder):
        if files:
            return True
    return False


def held_by(root, actor: str) -> list[str]:
    """Every path in a namespace of `actor` (its own key and each of its matter keys), as the vault holds them.

    The caller binds the principal whose view it reads: a restricted member's view holds no other member's path.
    """
    from ..collection_store.connection import CollectionStoreError
    from ..vault_store import read as store_read

    try:
        with store_read.snapshot(root) as snap:
            conn = snap.connection
            # `actor~` .. `actor~` + the last code point spans every matter key of the actor, in key order.
            return sorted({
                path
                for source, column in _sources(conn)
                for (path,) in conn.execute(
                    f"SELECT {column} FROM {source} WHERE {sql_key(column)} = ? "
                    f"OR ({sql_key(column)} >= ? AND {sql_key(column)} < ?)",
                    (actor, f"{actor}{_MATTER_SEPARATOR}", f"{actor}{_MATTER_SEPARATOR}\U0010ffff"))
            })
    except CollectionStoreError as error:
        if error.code not in (store_read.NOT_ACTIVE, "COLLECTION_STORE_ABSENT"):
            raise
    return _folder_paths(root, actor)


def _folder_paths(root, actor: str) -> list[str]:
    """`held_by` for a vault whose pages are files: the files under each namespace folder of the actor."""
    from .. import kbdir

    prefix = kbdir.managed_join("")
    base = Path(root) / prefix
    found: list[str] = []
    try:
        with os.scandir(base) as trees:
            tree_names = sorted(entry.name for entry in trees if entry.is_dir(follow_symlinks=False))
    except FileNotFoundError:
        return found
    for tree in tree_names:
        try:
            with os.scandir(base / tree) as entries:
                holders = sorted(entry.name for entry in entries
                                 if entry.name.lower() == SEGMENT.lower() and entry.is_dir(follow_symlinks=False))
            for holder in holders:
                with os.scandir(base / tree / holder) as keyed:
                    names = sorted(entry.name for entry in keyed if entry.is_dir(follow_symlinks=False))
                for name in names:
                    if actor_of(key_of(f"{SEGMENT}/{name}/x") or "") != actor:
                        continue
                    top = base / tree / holder / name
                    for folder, _directories, files in os.walk(top):
                        found.extend((Path(prefix) / tree / holder / name / Path(folder).relative_to(top) / name_)
                                     .as_posix() for name_ in files)
        except FileNotFoundError:
            continue
    return sorted(found)
