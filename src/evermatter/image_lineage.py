"""Keep a saved image's parent citation separate from private proof of how it was rendered."""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Mapping
from pathlib import Path, PurePosixPath

from . import request_budget

# A process remembers digests only. Eviction costs a verdict, never an upload or its provenance.
_MAX_RENDERS = 4096
_RENDERS: dict[bytes, tuple[str, str]] = {}
_LOCK = threading.Lock()
# An optional read must leave most of the sub-second save budget for the attachment itself.
_VERIFY_SECONDS = 0.1
_READERS = threading.BoundedSemaphore(2)


def validate(arguments: Mapping) -> dict | None:
    """Check a save's recipe before fetching a file, also on the direct writer path."""
    from . import source_capture, upload_tokens

    claim = arguments.get("derivative")
    if claim is None:
        return None
    files = arguments.get("files")
    # These save_source fields select incompatible input and receipt protocols.
    excludes = ("adoption", "upload", "passages", "correction", "source_identity", "capture_reservation", "import_identity")
    if (not files or len(files) != 1 or arguments.get("content") or arguments.get("fetch_link")
            or any(arguments.get(name) is not None for name in excludes)):
        raise ValueError("INVALID_DERIVATIVE: send the view's derivative with exactly one file in a new Source")
    error = "INVALID_DERIVATIVE: copy derivative from the region or tile returned by read_media"
    if not isinstance(claim, dict):
        raise ValueError(error)
    path = claim.get("path")
    if (not isinstance(path, str) or not path or path != path.strip() or len(path) > 1024
            or path.startswith("/") or "\\" in path or "\x00" in path or path.splitlines() != [path]
            or path != PurePosixPath(path).as_posix() or ".." in PurePosixPath(path).parts):
        raise ValueError(error)
    try:
        digest = source_capture.validate_sha256(claim.get("original_sha256"))
        path.encode()
    except ValueError:
        raise ValueError(error) from None
    recipe = {k: v for k, v in claim.items() if k not in ("path", "original_sha256")}
    checked = upload_tokens.image_recipe(recipe)
    if checked is None:
        raise ValueError(error)
    return {"path": path, "original_sha256": digest, **checked}


def _key(root: Path, claim: dict) -> bytes:
    from .artifact_recovery import deployment

    return hashlib.sha256(json.dumps([deployment(root), claim], sort_keys=True).encode()).digest()


def rendered(root: Path, path: str, original_sha256: str, recipe: dict, part, decoder: str, *,
             digest: str | None = None) -> dict:
    """Return a ready-to-save claim, remembering only the exact PNGs the server actually rendered."""
    claim = {"path": path, "original_sha256": original_sha256, **recipe}
    if part.format == "png" and part.scale == 1 and not part.lossy:
        key = _key(root, claim)
        proof = digest or hashlib.sha256(part.data).hexdigest(), decoder
        with _LOCK:
            _RENDERS[key] = proof
            if len(_RENDERS) > _MAX_RENDERS:
                del _RENDERS[next(iter(_RENDERS))]
    return claim


def lineage(root: Path, claim: dict, digest: str) -> tuple[str | None, dict]:
    """Bind the citation at commit. Only the private receipt carries a claim and its render verdict."""
    from . import artifact_recovery, duplicates, originals, reserved_paths, transcript_links, vault
    from .governance.principal import request_scope

    who = artifact_recovery.delegated_principal()
    declared = {**claim, "verdict": "declared"}
    if not who.resolved or not request_budget.can_afford(request_budget.DELIVERY_RESERVE_SECONDS + _VERIFY_SECONDS):
        return None, declared

    def check():
        path = claim["path"]
        with request_scope(who), request_budget.bound_to(budget.remaining()), artifact_recovery.stage(
            root, path, who, expected_sha256=claim["original_sha256"], materialize=False, strict_exit=True,
        ) as (held, _):
            parent = originals.bound_companion(root, path)
            if held.relative_path != path or parent is None or duplicates.withheld(root, parent[0]):
                return None, declared
            page = parent[0]
            target = page.removesuffix(".md")
            # A wiki link with a fragment, alias or a second link would name a different parent.
            if (page != target + ".md" or not target or target.strip() != target or target.endswith(".md")
                    or any(char in target for char in "[]|#\n\r")):
                return None, declared
            key = _key(root, claim)
            with _LOCK:
                proof = _RENDERS.get(key)
            result = declared
            if proof is not None and proof[0] == digest:
                result = {**claim, "verdict": "verified", "decoder": proof[1]}
            return transcript_links.link_to(page), result

    # A worker that finishes after the deadline holds only a read. It never writes a citation or verdict.
    try:
        with request_budget.bound_to(_VERIFY_SECONDS) as budget:
            return request_budget.bounded_blocking_call(
                check, remaining=budget.remaining, slots=_READERS, wait_for_slot=False, thread_name="image-lineage",
            )
    except (artifact_recovery.RecoveryUnavailable, reserved_paths.ReservedPathLeafError, vault.FrontmatterError,
            vault.VaultPathError, request_budget.ReadBudgetExhausted, OSError, UnicodeError):
        return None, declared
