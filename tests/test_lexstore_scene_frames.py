"""A video's stored frames never reorder the other pages of a lexical search."""

from __future__ import annotations

from pathlib import Path

import pytest

from evermatter import bm25, lexstore

pytestmark = pytest.mark.skipif(not lexstore.fts5_available(), reason="this SQLite build lacks FTS5")

TALK = "Knowledge Base/Evidence/Talks/video"


def _page(root: Path, rel: str, body: str, *fields: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(["---", "type: source", "updated: 2026-01-01", *fields, "---", body, ""]), encoding="utf-8")


def _rows(root: Path, rung: str) -> list[tuple[str, float]]:
    query = "people build copper turbines"
    if rung == "python":
        corpus = {p.relative_to(root).as_posix(): bm25.tokenize(p.read_text().split("---", 2)[2]) for p in sorted(root.rglob("*.md"))}
        rows = bm25.score_token_corpus(corpus, bm25.tokenize(query, query=True), 500)
    else:
        everything = {p.relative_to(root).as_posix() for p in root.rglob("*.md")}
        rows = lexstore.search_bm25(root, query, 500, admitted_paths=everything if rung == "admitted" else None)
    assert rows is not None
    return [(path, round(score, 9)) for path, score in rows if ".frames/" not in path]


@pytest.mark.parametrize("rung", ["admitted", "unrestricted", "python"])
def test_frames_of_one_video_keep_the_order_of_every_other_page(tmp_path, rung):
    """The long talk about turbines leads the short chat that only says `people`, at 0 frames and at 120."""
    bare, framed = tmp_path / "bare", tmp_path / "framed"
    for root in (bare, framed):
        _page(root, f"{TALK}/turbines.mp4.md", "people build copper turbines " * 4 + "filler talk " * 900, "media_type: video")
        for n in range(12):
            _page(root, f"{TALK}/chat{n}.mp4.md", "people " * (30 - n) + "filler talk " * (200 + 60 * n), "media_type: video")
        for n in range(20):
            _page(root, f"Knowledge Base/Notes/note{n}.md", f"copper note {n} " + "word " * 40)
    for n in range(120):
        name = f"scene-{n + 1:03d}-t{n * 9000}ms.jpg"
        _page(framed, f"{TALK}/turbines.mp4.frames/{name}.md", "copper turbines agenda", "media_type: image",
              f"media_file: {TALK}/turbines.mp4.frames/{name}", f"parent_media: {TALK}/turbines.mp4", f"frame_ts: {n * 9.0}")
    # FTS5's own scorer serves an unrestricted reader of a vault without frames, with another k1, so that
    # reader's order is compared with the admitted one's.
    without, beside = _rows(bare, "admitted" if rung == "unrestricted" else rung), _rows(framed, rung)
    assert [path for path, _score in beside] == [path for path, _score in without]
