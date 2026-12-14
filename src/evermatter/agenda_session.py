"""The session `evermatter agenda` opens for itself when no token file is set: minted, used once, revoked.

The command mints a local owner session through the same authority as `evermatter auth issue-local`, labelled
with `CLIENT_ID` and expiring `GRACE_S` after the call's deadline. It sends that session's token with its one
request, and revokes the session when the request ends, whatever its outcome. The token stays in this process:
it is never written to disk or printed. A run killed mid-call leaves a session that expires by itself.

It reads the session settings as the service does: each setting from the environment, else from the service's
`service.env`. It imports the session settings and store only, never vault code: the store holds sessions, not
notes.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from datetime import UTC, datetime

from ._hooks import evermatter_local_credentials as credentials

#: The client label of the command's own session. It reaches the service's access log lines and
#: `evermatter auth sessions`, so it names the read and nothing about the caller.
CLIENT_ID = "agenda-read"
#: How long the session outlives the call's deadline. The service may still check it while it finishes an answer
#: the command stopped waiting for; a run killed mid-call leaves a session that expires this soon after.
GRACE_S = 15.0
#: The revoke's own bound, after the answer. A session left unrevoked still expires by itself.
REVOKE_BOUND_S = 2.0
_REVOKE_REASON = "agenda-read-finished"

Reader = Callable[[credentials.Lane, float], tuple[int, dict]]


class _Unavailable(Exception):
    def __init__(self, cause: str, message: str) -> None:
        super().__init__(message)
        self.cause, self.message = cause, message


def read_with_own_session(read: Reader, deadline: float) -> tuple[int, dict]:
    """Mint a session, run `read` with its lane by `deadline`, revoke the session, and return `read`'s outcome.

    A failed revoke leaves the outcome as it is and adds `diagnostics.local_session` to the envelope.
    """
    from . import agenda_client

    origin, miss = credentials.listener_origin()
    if origin is None:
        return agenda_client.refusal("LOCAL_SERVICE_UNREACHABLE", miss.message, cause=miss.cause)
    try:
        authority, identity = _authority()
        return asyncio.run(_mint_read_revoke(authority, identity, origin, read, deadline))
    except _Unavailable as error:
        return agenda_client.refusal("LOCAL_SESSION_UNAVAILABLE", error.message, cause=error.cause)


def _authority():
    """The local session authority and owner identity, from the environment, else from `service.env`."""
    from . import env_compat

    path = credentials.service_env_path()
    if path is not None and path.is_file():
        try:
            settings, conflicts = env_compat.dotenv_settings(path)
        except OSError as error:
            raise _Unavailable("session_settings", f"the service's settings file {path} cannot be read "
                               f"({error.strerror or error}); check its permissions") from None
        if conflicts:
            names = ", ".join(f"{conflict.alias} and {conflict.canonical}" for conflict in conflicts)
            raise _Unavailable("session_settings", f"the service's settings file {path} sets {names} to different "
                               "values; keep one name for each setting")
        # The environment keeps what it sets, as the port lookup does; the file fills each gap.
        env_compat.apply_settings(settings, override=False)
    env_compat.promote_legacy()
    try:
        env_compat.refuse_process_conflicts(every_setting=True)
    except env_compat.SettingsConflict as conflict:
        raise _Unavailable("session_settings", str(conflict)) from None
    # After the settings are in place: the session store's folder is read from them when fastmcp loads.
    from . import session_settings
    from .auth_sessions import SessionStoreUnavailable

    try:
        identity = session_settings.local_owner_identity()
        authority = session_settings.build_local_session_authority()
    except (SessionStoreUnavailable, OSError) as error:
        raise _Unavailable("session_store", _store_message(error)) from None
    except (RuntimeError, ValueError) as error:
        raise _Unavailable("session_settings", f"{error}; set that in the environment or in the service's "
                           "service.env, or set EVERMATTER_LOCAL_TOKEN_FILE to a token from "
                           "`evermatter auth issue-local`") from None
    return authority, identity


def _store_message(error: BaseException) -> str:
    return (f"the session store cannot issue a session ({type(error).__name__}); check the session storage "
            "settings and that the store is reachable, or set EVERMATTER_LOCAL_TOKEN_FILE to a token from "
            "`evermatter auth issue-local`")


async def _mint_read_revoke(authority, identity, origin: str, read: Reader, deadline: float) -> tuple[int, dict]:
    from . import agenda_client
    from .auth_sessions import SessionStoreUnavailable
    from .session_settings import LOCAL_SCOPES

    left = deadline - time.monotonic()
    if left <= 0:
        return agenda_client.deadline_passed()
    try:
        # A mint cut short by the deadline may leave a stored session; it expires by itself.
        bearer, record = await asyncio.wait_for(
            authority.issue_expiring(
                client_id=CLIENT_ID, scopes=LOCAL_SCOPES, identity=identity, ttl_seconds=left + GRACE_S,
            ),
            timeout=left,
        )
    except TimeoutError:
        return agenda_client.deadline_passed()
    except (SessionStoreUnavailable, OSError) as error:
        raise _Unavailable("session_store", _store_message(error)) from None
    try:
        code, envelope = await asyncio.to_thread(read, credentials.Lane("local", origin, bearer), deadline)
    finally:
        problem = await _revoke(authority, record)
    if problem is not None:
        diagnostics = envelope.setdefault("diagnostics", {})
        if isinstance(diagnostics, dict):
            diagnostics["local_session"] = problem
    return code, envelope


async def _revoke(authority, record) -> dict | None:
    """Revoke the command's session and delete its records; describe a failure, or return None when both happen.

    Deleting keeps the store from growing by two records on every call. A session left by a killed run stays.
    """
    from .auth_sessions import SessionStoreUnavailable

    revoked = False

    async def revoke_then_delete() -> bool:
        nonlocal revoked
        revoked = await authority.tombstone(record.session_id, reason=_REVOKE_REASON)
        return revoked and await authority.delete_expiring(record.session_id, client_id=CLIENT_ID)

    try:
        if await asyncio.wait_for(revoke_then_delete(), timeout=REVOKE_BOUND_S):
            return None
        failure = "record_kept" if revoked else "session_not_found"
    except (TimeoutError, SessionStoreUnavailable, OSError) as error:
        failure = type(error).__name__
    expires = datetime.fromtimestamp(record.expires_at, UTC).isoformat(timespec="seconds")
    if revoked:
        return {
            "code": "LOCAL_SESSION_NOT_REMOVED",
            "message": f"the command's own session was revoked, but its record stays in the session store ({failure})",
            "session_id": record.session_id,
        }
    return {
        "code": "LOCAL_SESSION_NOT_REVOKED",
        "message": f"the command's own session was not revoked ({failure}); it expires by itself at {expires}, "
                   f"or end it now with `evermatter auth revoke -- {record.session_id}`",
        "session_id": record.session_id,
        "expires_at": expires,
    }
