#!/usr/bin/env python3
"""Measure the background restore of an evicted original (openspec change serve-media-moments, task 1.4).

The probe builds a temporary vault with a real filesystem media store and real age encryption, files a random
original, offloads it and evicts it. It first restores a smaller original, so this process has a recent throughput
and the estimate is not `unknown`. Then it reads the evicted original as a media read does
(`open_original(restore="background")`) and reports:

- the time to the `MEDIA_RESTORING` answer;
- the background restore's duration, from the read until its restore thread ends (then the read opens it locally);
- the estimate the answer carried, and its ratio to that duration.

Everything lives in one temporary directory that the probe deletes. Write the report outside the repository; a pull
request states the outcome only.

    nice -n 19 uv run --frozen python scripts/media_restore_probe.py --size-mib 64
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FIXTURE_VAULT = REPO / "tests" / "fixtures"
RESTORE_THREAD = "media-background-restore"
MiB = 1024 * 1024


def _store(scratch: Path, vault: Path, size: int) -> None:
    """Configure a filesystem test store for `vault`, keyed with a fresh age identity whose export is confirmed."""
    from evermatter import media_replicas, media_store

    identity = scratch / "identity"
    subprocess.run(["age-keygen", "-o", str(identity)], capture_output=True, check=True)
    recipient = subprocess.run(["age-keygen", "-y", str(identity)], capture_output=True, text=True,
                               check=True).stdout.strip()
    (scratch / "name-key").write_bytes(os.urandom(32))
    objects = scratch / "objects"
    objects.mkdir()
    media_store.write_store_marker(objects, "probe-store")
    room = 4 * size + 64 * MiB
    values = {"store": "probe-store", "adapter": "filesystem-test", "root": str(objects), "key_version": "1",
              "recipient": recipient, "identity_path": str(identity), "name_key_path": str(scratch / "name-key"),
              "enabled": True, "eviction_enabled": True, "max_temporary_bytes": room, "max_hydrations": 2,
              "minimum_idle_seconds": 0, "eviction_target": 0.7, "eviction_margin": 0.1, "allowance_bytes": room,
              # The hard floor is sized for an owner's whole volume; this throwaway vault needs only its own room.
              "small_save_floor_bytes": 1024**3}
    config = scratch / "media.json"
    config.write_text(json.dumps({"vaults": {str(vault): values}}))
    os.environ["EVERMATTER_MEDIA_STORE_CONFIG"] = str(config)
    media_replicas.confirm_key_export(vault)


def _evicted(vault: Path, name: str, size: int) -> Path:
    """File `size` random bytes as an original, offload it to the store and evict its local copy."""
    from evermatter import media_jobs, media_store, originals, preserve
    from evermatter.governance.principal import library_scope

    source = vault.parent / f"{name}.bin"
    with source.open("wb") as sink:
        for _ in range(size // MiB):
            sink.write(os.urandom(MiB))
        sink.write(os.urandom(size % MiB))
    with library_scope(), source.open("rb") as stream:
        captured = preserve.preserve(vault, scope="Probe", category=name, filename=f"{name}.wav",
                                     content_stream=stream)
    source.unlink()
    path = vault / captured.path
    ledger = media_jobs.MediaJobStore(vault)
    queued = ledger.get_by_binary(path, media_type=media_jobs.OFFLOAD_MEDIA_TYPE)
    claimed = ledger.claim_next() if queued is not None else None
    media_store.offload(vault, path)
    if claimed is not None:
        ledger.complete_offload(claimed)
        ledger.complete(claimed)
    if not media_store.evict(vault, path) or originals.original_state(vault, path).state != "evicted":
        raise SystemExit(f"the probe could not evict {name}")
    return path


def _read(vault: Path, path: Path):
    """One background-restore open, timed: (seconds, the MediaRestoring answer or None when it opened)."""
    from evermatter import media_restore, media_store

    started = time.monotonic()
    try:
        with media_store.open_original(vault, path, read=True, restore=media_store.RESTORE_BACKGROUND):
            return time.monotonic() - started, None
    except media_restore.MediaRestoring as restoring:
        return time.monotonic() - started, restoring


def _wait_for_restore(vault: Path, path: Path, since: float, limit: float) -> float:
    """Seconds from `since` until the restore thread ends; then the read must open the original locally."""
    deadline = since + limit
    for thread in [item for item in threading.enumerate() if item.name == RESTORE_THREAD]:
        thread.join(max(0.0, deadline - time.monotonic()))
        if thread.is_alive():
            raise SystemExit(f"the restore did not finish within {limit:g} s")
    finished = time.monotonic() - since
    _, restoring = _read(vault, path)
    if restoring is not None:
        raise SystemExit(f"the restore ended but the read still answers {restoring.code}")
    return finished


def _midway(vault: Path, path: Path, size: int, deadline: float):
    """(when, answer) for the first retry that finds half the bytes restored, or None if the restore ended first."""
    while time.monotonic() < deadline:
        _, restoring = _read(vault, path)
        if restoring is None:
            return None
        if restoring.remaining_bytes <= size // 2:
            return time.monotonic(), restoring
        time.sleep(0.1)
    return None


def measure(size: int, warmup: int, limit: float) -> dict:
    scratch = Path(tempfile.mkdtemp(prefix="media-restore-probe-"))
    try:
        os.environ["XDG_STATE_HOME"] = str(scratch / "state")
        vault = scratch / "vault"
        shutil.copytree(FIXTURE_VAULT, vault)
        os.environ["EVERMATTER_VAULT_PATH"] = str(vault)
        from evermatter import state_migration

        authority = state_migration.assert_offline_migration_authority(source="media restore probe")
        state_migration.migrate_vault_state_offline(vault, authority=authority)
        state_migration.require_vault_state_ready(vault)
        _store(scratch, vault, size)

        # A first restore, so the measured one has a recent throughput to estimate from.
        warm = _evicted(vault, "warmup", warmup)
        asked = time.monotonic()
        first_answer, first = _read(vault, warm)
        first_restore = _wait_for_restore(vault, warm, asked, limit)

        target = _evicted(vault, "measured", size)
        asked = time.monotonic()
        answer_seconds, restoring = _read(vault, target)
        if restoring is None:
            raise SystemExit("the evicted original opened without a restore")
        midway = _midway(vault, target, size, asked + limit)
        # The restore starts inside the answer, so its duration runs from the request.
        restore_seconds = _wait_for_restore(vault, target, asked, limit)
        estimate = restoring.estimate_seconds
        if midway is not None:
            at, mid = midway
            left = restore_seconds - (at - asked)
            midway = {"remaining_bytes": mid.remaining_bytes, "seconds_left": round(left, 3),
                      "estimate_seconds": "unknown" if mid.estimate_seconds is None else mid.estimate_seconds,
                      "estimate_to_seconds_left": None if mid.estimate_seconds is None
                      else round(mid.estimate_seconds / max(left, 1e-6), 2)}
        return {
            "size_bytes": size,
            "warmup": {"size_bytes": warmup, "answer_seconds": round(first_answer, 4),
                       "estimate": "unknown" if first is None or first.estimate_seconds is None
                       else first.estimate_seconds,
                       "restore_seconds": round(first_restore, 3)},
            "answer_seconds": round(answer_seconds, 4),
            "restore_seconds": round(restore_seconds, 3),
            "estimate_seconds": "unknown" if estimate is None else estimate,
            "estimate_to_duration": None if estimate is None else round(estimate / max(restore_seconds, 1e-6), 2),
            "remaining_bytes_at_answer": restoring.remaining_bytes,
            # A retry once half the bytes are back: its estimate against the time the restore still took.
            "midway_retry": midway,
        }
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--size-mib", type=int, default=64, help="the measured original's size (default 64)")
    parser.add_argument("--warmup-mib", type=int, default=8, help="the first restore's size (default 8)")
    parser.add_argument("--limit-seconds", type=float, default=600.0, help="give up on a restore after this")
    parser.add_argument("--output", type=Path, help="write the JSON report here (default: stdout)")
    args = parser.parse_args()
    if shutil.which("age") is None or shutil.which("age-keygen") is None:
        print("not run: the filesystem store's encryption needs age and age-keygen", file=sys.stderr)
        return 2
    report = measure(args.size_mib * MiB, args.warmup_mib * MiB, args.limit_seconds)
    text = json.dumps(report, indent=2)
    if args.output is None:
        print(text)
    else:
        args.output.write_text(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
