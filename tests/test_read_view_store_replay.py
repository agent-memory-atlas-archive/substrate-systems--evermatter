"""The guarded note operations under a read view, in store mode, while a just-written note's derivation is pending.

A search under the view waits for the derivation (`owner-memory-read-view` design D4). The note operations name
one note, and they answer for the caller's in-scope note before its derivation runs.
"""

from __future__ import annotations

import hashlib

import pytest
from _vault_backend import coordinator_url as coordinator_url
from _vault_backend import prepare_vault, write_page
from _vault_backend import vault_backend as vault_backend
from test_read_views import OFF_VIEW, VIEW, _declare, _missing_alike, _serve

from evermatter import guarded_notes, semantic_writes, server
from evermatter.governance import principal
from evermatter.vault_store import derivation, read

pytestmark = pytest.mark.timeout(300)

PENDING = "Knowledge Base/Notes/Insights/harbour-tide-drift.md"
PENDING_BYTES = b"---\ntype: insight\n---\n\n# Harbour tide drift\n\nThe tide table shifts.\n"
OUTSIDE = "Knowledge Base/Notes/Insights/harbour-tide-aside.md"
OUTSIDE_BYTES = f"---\ntype: insight\ntags: [{OFF_VIEW}]\n---\n\n# Harbour tide aside\n\nAn aside.\n".encode()
MISSING = "Knowledge Base/Notes/Insights/no-such-note.md"


def _pending(vault) -> int:
    with read.snapshot(vault) as view:
        return derivation.lag(view.connection)[0]


def _resend_create(vault, destination: str) -> None:
    """The admission that runs before a create's key or draft replay, for a draft that committed `destination`."""
    token = semantic_writes.DraftToken(
        writer="note", operation="create", destination=destination, render_date="2026-01-01",
    ).encode()
    guarded_notes.admit_create_target(vault, {"draft_token": token})


@pytest.mark.parametrize("vault_backend", ["store"], indirect=True)
def test_a_note_committed_under_the_view_answers_before_its_derivation_runs(vault, monkeypatch):
    """A read or create resend that refuses the caller's own in-scope note until its derivation runs, so the
    caller cannot confirm a write it just made; or one that answers for an outside note whose rows are pending."""
    _declare(vault)
    prepare_vault(vault)
    monkeypatch.setattr(server, "load_dotenv", lambda *_arguments, **_keywords: None)
    # The commits' rows stay pending, and no store thread in this process derives them. The note commits through
    # the store writer: a served create in this fixture refuses, because its coordinator never enrolled the store.
    monkeypatch.setattr(derivation, "drain", lambda *_arguments, **_keywords: None)
    write_page(vault, PENDING, PENDING_BYTES)
    write_page(vault, OUTSIDE, OUTSIDE_BYTES)
    assert _pending(vault) == 2, "the notes' rows must be pending to mean anything"

    async def scenario(call):
        return [(await call("notes.read", {"path": path})) for path in (PENDING, OUTSIDE, MISSING)]

    (reply, meta), (outside, _), (missing, _) = _serve(scenario)
    assert _pending(vault) == 2, "the reads must run while the derivation is still pending"
    _missing_alike(outside, missing, OUTSIDE, MISSING)
    assert reply.get("content_hash") == hashlib.sha256(PENDING_BYTES).hexdigest(), reply
    assert meta.get("io.exomem/read_view") == VIEW, meta

    with principal.request_scope(principal.owner_principal(surface="mcp").with_read_view(VIEW)):
        _resend_create(vault, PENDING)
        guarded_notes.admit_status_change(vault, {"path": PENDING})
        guarded_notes.admit_supersede_target(vault, {"path": PENDING})
        with pytest.raises(ValueError, match="^WRITE_REFUSED"):
            _resend_create(vault, OUTSIDE)
        with pytest.raises(ValueError, match="^NOT_FOUND"):
            guarded_notes.admit_status_change(vault, {"path": OUTSIDE})
        with pytest.raises(ValueError, match="OLD_NOT_FOUND"):
            guarded_notes.admit_supersede_target(vault, {"path": OUTSIDE})
