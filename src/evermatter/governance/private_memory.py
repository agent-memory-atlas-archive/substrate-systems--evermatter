"""An administrator's one-time reassignment or deletion of a removed member's private memory.

govern-workspaces-and-releases, task 2.4. A removed member's namespace key matches no request, so its private memory
is hidden from every member and from the owner. This module is the one way back: an administrator or the owner moves
it into a current member's namespace, or deletes it. The member must be absent from the applied revision, because
otherwise an administrator could take a current member's memory and read it.

The state of an operation is the data itself: an object still under the removed member's key has not been handled.
A repeat of the same call therefore resumes after a crash and moves the rest into the same fresh folder, so the
operation needs no journal of its own. Each object goes through the vault's own move or delete door, which keeps the
store, the derived rows and the companions of that object in step. A preview counts and never names a path.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .. import cloud_cell, kbdir, writer_lease
from . import principal as principal_module
from . import private_namespace, workspace_members
from .principal import RequestPrincipal

#: The roles that may run the operation; `owner` and `administrator` of the protocol's closed role set.
# The location of a namespace's file is a closed layout that `reserved_paths` fixes, not vocabulary: the managed folder,
# one tree, the reserved segment, the key, then the rest of the path.
_LOCATION = re.compile(
    rf"^(?P<parent>{re.escape(kbdir.managed_join(''))}[^/]+)/(?P<holder>{re.escape(private_namespace.SEGMENT)})/"
    r"(?P<key>[^/]+)/(?P<rest>.+)$",
    re.IGNORECASE,
)
#: Hex digits of the operation id, which names the fresh folder that a reassignment fills.
_ID_LENGTH = 16

PREVIEW = "preview"
REASSIGN = "reassign"
DELETE = "delete"
#: The closed actions of the governance operation; a preview changes nothing.
ACTIONS = (PREVIEW, REASSIGN, DELETE)


class PrivateMemoryRefused(Exception):  # noqa: N818 - a refusal that the governance tool answers with its code
    """A refusal that names what to change; nothing was moved or deleted."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(reason)
        self.code, self.reason = code, reason


@dataclass(frozen=True, slots=True)
class _Object:
    """One file of a removed member's namespace: the folder that holds the namespace, its key and the rest of the path."""

    parent: str
    holder: str
    key: str
    rest: str

    @property
    def path(self) -> str:
        return f"{self.parent}/{self.holder}/{self.key}/{self.rest}"

    @classmethod
    def of(cls, path: str) -> _Object | None:
        """The object that `path` names. A path outside a namespace, or in one that no tree holds directly, names none."""
        found = _LOCATION.match(path)
        key = private_namespace.key_of(path)
        if found is None or key is None or found.group("key").lower() != key:
            return None
        return cls(found.group("parent"), found.group("holder"), found.group("key"), found.group("rest"))


def _refuse(code: str, reason: str) -> PrivateMemoryRefused:
    return PrivateMemoryRefused(code, reason)


def _applied(root: Path) -> workspace_members.Revision:
    try:
        applied = workspace_members.applied(root)
    except workspace_members.WorkspaceAccessUnavailable as outcome:
        raise _refuse(outcome.code, str(outcome)) from None
    if applied is None:
        raise _refuse(
            "PRIVATE_MEMORY_NO_WORKSPACE",
            "This vault has no workspace members, so it holds no member's private memory.",
        )
    return applied


def require_administrator(root: Path, who: RequestPrincipal) -> workspace_members.Revision:
    """The applied revision, once `who` is an administrator or the owner of it. Reads the record afresh each call."""
    applied = _applied(root)
    try:
        allowed = workspace_members.administers(root, who)
    except workspace_members.WorkspaceAccessUnavailable as outcome:
        raise _refuse(outcome.code, str(outcome)) from None
    if not allowed:
        raise _refuse(
            "PRIVATE_MEMORY_ADMINISTRATOR_REQUIRED",
            "Only a workspace administrator or the workspace owner can reassign or delete a removed member's private memory.",
        )
    return applied


def _removed(applied: workspace_members.Revision, member: object) -> str:
    actor = cloud_cell.canonical_app_id(member)
    if actor is None:
        raise _refuse("PRIVATE_MEMORY_MEMBER_INVALID", "`member` must be the removed member's actor id, in lowercase.")
    if actor in applied.members:
        raise _refuse(
            "PRIVATE_MEMORY_MEMBER_CURRENT",
            "That person is still a member of the workspace, so their private memory stays theirs. "
            "Remove them from the workspace first.",
        )
    return actor


def _recipient(applied: workspace_members.Revision, target: object) -> str:
    actor = cloud_cell.canonical_app_id(target)
    if actor is None or actor not in applied.members:
        raise _refuse(
            "PRIVATE_MEMORY_TARGET_INVALID",
            "`to_member` must be the actor id of a current member of the workspace.",
        )
    return actor


def operation_id(applied: workspace_members.Revision, action: str, member: str, target: str | None) -> str:
    """The name of one operation: the same call under the same revision always names the same fresh folder."""
    seed = "\x1f".join((applied.revision_id, action, member, target or ""))
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:_ID_LENGTH]


def _objects(root: Path, member: str) -> list[_Object]:
    """Every file under a namespace of `member`, in a stable order."""
    held = (_Object.of(path) for path in private_namespace.held_by(root, member))
    return sorted((item for item in held if item is not None), key=lambda item: item.path)


def _counts(objects: list[_Object]) -> dict[str, int]:
    """What a preview and a result report: counts of pages and attachments, and of the work contexts that hold them."""
    pages = sum(1 for item in objects if item.rest.lower().endswith(".md"))
    return {
        "pages": pages,
        "attachments": len(objects) - pages,
        "matters": len({item.key for item in objects if private_namespace.matter_of(item.key) is not None}),
    }


def preview(root: Path, who: RequestPrincipal, member: object, target: object = None) -> dict:
    """What an operation would move (with `target`) or delete (without): counts only, and the id its commit resumes under."""
    root = Path(root)
    applied = require_administrator(root, who)
    actor = _removed(applied, member)
    recipient = _recipient(applied, target) if target is not None else None
    with _as_vault_owner():
        counts = _counts(_objects(root, actor))
    held = f"{counts['pages']} pages and {counts['attachments']} attachments" if counts["pages"] + counts["attachments"] else "no private memory"
    action = REASSIGN if recipient is not None else DELETE
    return {
        "outcome": f"The removed member holds {held}. Nothing was changed.",
        "status": "preview",
        "action": action,
        "operation_id": operation_id(applied, action, actor, recipient),
        "counts": counts,
    }


def reassign(root: Path, who: RequestPrincipal, member: object, target: object) -> dict:
    return _commit(Path(root), who, member, target, REASSIGN)


def delete(root: Path, who: RequestPrincipal, member: object) -> dict:
    return _commit(Path(root), who, member, None, DELETE)


@contextmanager
def _as_vault_owner() -> Iterator[None]:
    """Run the vault's own doors as its owner-local caller.

    `library_scope` is a no-op under a request, so that a helper never lifts a request to the owner. This operation
    must act on objects that its caller's own namespace never reaches, and it binds the owner here, once, after
    `require_administrator` has named the caller. Every door still applies its own rules to each object.
    """
    with principal_module.request_scope(principal_module.owner_principal(surface="library")):
        yield


def _commit(root: Path, who: RequestPrincipal, member: object, target: object, action: str) -> dict:
    # The recheck under the writer lease decides: a revision applied while the call waited can end the caller's role
    # or return the removed member to the workspace.
    manager = writer_lease.active_manager()
    with manager.mutation_guard(root, operation="private_memory"):
        applied = require_administrator(root, who)
        actor = _removed(applied, member)
        recipient = _recipient(applied, target) if action == REASSIGN else None
        identity = operation_id(applied, action, actor, recipient)
        with _as_vault_owner():
            found = _objects(root, actor)
            for item in found:
                _handle(root, item, action, recipient, identity)
            left = len(_objects(root, actor))
    if not found:
        return {"outcome": "The removed member holds no private memory. Nothing was changed.", "status": "complete",
                "action": action, "operation_id": identity, "counts": {"handled": 0, "remaining": 0}}
    handled = len(found) - left
    verb = "moved" if action == REASSIGN else "deleted"
    status = "complete" if not left else "partial"
    outcome = (f"The removed member's private memory is {verb}: {_files(handled)}."
               if status == "complete"
               else f"{_files(handled)} {verb}. {_files(left)} could not be {verb} and stay hidden. "
                    "Repeat the call to retry them.")
    return {"outcome": outcome, "status": status, "action": action, "operation_id": identity,
            "counts": {"handled": handled, "remaining": left}}


def _files(count: int) -> str:
    return f"{count} file" if count == 1 else f"{count} files"


def _handle(root: Path, item: _Object, action: str, recipient: str | None, identity: str) -> None:
    """Move or delete one file through its door. A refusal leaves the file where it is, hidden, for the next call.

    A file that an earlier door call already took along with its page is gone: the door reports it as not found.
    """
    from .. import delete_file, move_file

    try:
        if action == DELETE:
            delete_file.delete_file(
                root, path=item.path, confirm=True, force_orphan=True, force_superseded=True,
                allow_curated=True, retire_private_memory=True,
            )
        else:
            destination = private_namespace.folder(
                private_namespace.key_for(recipient, private_namespace.matter_of(item.key)), item.parent)
            move_file.move_file(root, old_path=item.path, new_path=f"{destination}/{identity}/{item.rest}",
                                update_wikilinks=False, allow_curated=True)
    except (delete_file.DeleteFileError, move_file.MoveFileError):
        return
