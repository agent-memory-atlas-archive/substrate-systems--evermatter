"""Apply a page's planned link and pointer edits to its original bytes."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .. import record_formats, vault
from ..cli_ops import OpError
from .facts import INGESTED_INTO
from .links import LinkEdit
from .pointers import PointerEdit

Locator = tuple[str | int, ...]


def _changed(path: str) -> OpError:
    return OpError("RELAYOUT_PAGE_CHANGED", f"{path} differs from the plan. Run relayout --plan again.")


@dataclass(frozen=True, slots=True)
class TextEdit:
    start: int
    old: str
    new: str

    def __post_init__(self) -> None:
        if type(self.start) is not int or self.start < 0 or not isinstance(self.old, str) or not isinstance(self.new, str):
            raise ValueError("a relayout edit needs a nonnegative offset and two text values")


@dataclass(frozen=True, slots=True)
class ScalarEdit:
    locator: Locator
    old: str
    new: str


def _splice(path: str, text: str, edits: Sequence[TextEdit]) -> tuple[str, tuple[TextEdit, ...]]:
    pieces: list[str] = []
    inverse: list[TextEdit] = []
    cursor = 0
    shift = 0
    for edit in sorted(edits, key=lambda edit: edit.start):
        start, old, new = edit.start, edit.old, edit.new
        end = start + len(old)
        if start < cursor or text[start:end] != old:
            raise _changed(path)
        pieces.extend((text[cursor:start], new))
        inverse.append(TextEdit(start + shift, new, old))
        shift += len(new) - len(old)
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces), tuple(inverse)


def _resolve_pointers(
    path: str, spans: Mapping[Locator, tuple[str, int, int]], edits: Sequence[PointerEdit],
) -> list[ScalarEdit]:
    resolved: dict[Locator, ScalarEdit] = {}
    for edit in edits:
        locators = (
            [key for key, (value, _, _) in spans.items() if key and key[0] == INGESTED_INTO and value == edit.old]
            if edit.field == INGESTED_INTO else [tuple(edit.field.split("."))]
        )
        if not locators:
            raise _changed(path)
        for locator in locators:
            resolved[locator] = ScalarEdit(locator, edit.old, edit.new)
    return list(resolved.values())


def pointer_declarations(path: str, text: str, edits: Sequence[PointerEdit]) -> list[ScalarEdit]:
    """Resolve each named pointer to the exact YAML scalars used for its governed write proof."""
    if not edits:
        return []
    header = vault._FM_PATTERN.match(text)
    if header is None:
        raise _changed(path)
    return _resolve_pointers(path, record_formats.frontmatter_string_spans(header.group(1)), edits)


def _pointers(
    path: str, text: str, edits: Sequence[PointerEdit], scalars: Sequence[ScalarEdit], restore: Mapping[Locator, TextEdit],
) -> list[TextEdit]:
    header = vault._FM_PATTERN.match(text)
    if header is None:
        raise _changed(path)
    block = header.group(1)
    spans = record_formats.frontmatter_string_spans(block)
    resolved = (*scalars, *_resolve_pointers(path, spans, edits))
    changes = {}
    for edit in resolved:
        span = spans.get(edit.locator)
        if span is None or span[0] != edit.old:
            raise _changed(path)
        _, start, end = span
        old = block[start:end]
        recovered = restore.get(edit.locator)
        new = _restored_scalar(old, edit.new, recovered)
        if new is None:
            new = json.dumps(edit.new)
            if old.endswith("\n"):
                new += "\r\n" if old.endswith("\r\n") else "\n"
        changes[start] = TextEdit(header.start(1) + start, old, new)
    return list(changes.values())


def _restored_scalar(old: str, value: str, recovered: TextEdit | None) -> str | None:
    if recovered is None or old != recovered.old:
        return None
    try:
        return recovered.new if vault.yaml.safe_load(recovered.new) == value else None
    except vault.yaml.YAMLError:
        return None


def scalar_positions(updated: bytes, inverse: Sequence[TextEdit]) -> list[dict]:
    """Record YAML locators for exact scalar inverses while the after-image is available."""
    text = updated.decode("utf-8")
    header = vault._FM_PATTERN.match(text)
    if header is None:
        return []
    by_offset = {edit.start: edit.old for edit in inverse}
    offset = header.start(1)
    return [
        {"locator": list(locator), "offset": start + offset}
        for locator, (_, start, end) in record_formats.frontmatter_string_spans(header.group(1)).items()
        if by_offset.get(start + offset) == text[start + offset:end + offset]
    ]


def scalar_edits(positions: Sequence, inverse: Sequence) -> dict[Locator, TextEdit]:
    """Read exact inverse scalars keyed by their structural field locators."""
    edits = (TextEdit(**value) for value in inverse)
    by_offset = {edit.start: edit for edit in edits}
    return {tuple(position["locator"]): by_offset[position["offset"]] for position in positions}


def recorded_scalars(audit: dict, previous: str | None) -> dict[Locator, TextEdit]:
    if previous is None:
        return {}
    positions = audit.get("scalar_positions", {}).get(previous, ())
    return scalar_edits(positions, audit["inverse_edits"][previous]) if positions else {}


def restored_values(data: bytes, restore: Mapping[Locator, TextEdit]) -> dict[Locator, str]:
    """The decoded values of still-exact audited scalar spans in a current declaration."""
    if not restore:
        return {}
    header = vault._FM_PATTERN.match(data.decode("utf-8"))
    if header is None:
        return {}
    raw = header.group(1)
    result = {}
    for locator, (_, start, end) in record_formats.frontmatter_string_spans(raw).items():
        prior = restore.get(locator)
        if prior is not None and prior.old == raw[start:end]:
            try:
                value = vault.yaml.safe_load(prior.new)
            except vault.yaml.YAMLError:
                continue
            if isinstance(value, str):
                result[locator] = value
    return result


def page_bytes(
    path: str, data: bytes, *, links: Sequence[LinkEdit], pointers: Sequence[PointerEdit],
    scalars: Sequence[ScalarEdit] = (),
) -> bytes:
    """Apply exact link spans and check each planned pointer's old value before writing it."""
    return prepare(path, data, links=links, pointers=pointers, scalars=scalars)[0]


def prepare(
    path: str, data: bytes, *, links: Sequence[LinkEdit], pointers: Sequence[PointerEdit],
    scalars: Sequence[ScalarEdit] = (), restore: Mapping[Locator, TextEdit] | None = None,
) -> tuple[bytes, tuple[TextEdit, ...]]:
    """Apply the plan and capture the exact inverse edits in the resulting page."""
    if not links and not pointers and not scalars:
        return data, ()
    text = data.decode("utf-8")
    edits = [TextEdit(edit.start, edit.old, edit.new) for edit in links]
    if pointers or scalars:
        edits.extend(_pointers(path, text, pointers, scalars, restore or {}))
    rewritten, inverse = _splice(path, text, edits)
    return rewritten.encode("utf-8"), inverse


def apply_inverse_plan(path: str, original: bytes, inverse: Sequence[TextEdit]) -> bytes:
    """Recover the forward edits from the journal's exact inverse plan."""
    return _splice(path, original.decode(), forward_edits(inverse))[0].encode()


def forward_edits(inverse: Sequence[TextEdit]) -> tuple[TextEdit, ...]:
    """Restore the original offsets, accounting for the length changes in earlier edits."""
    forward = []
    shift = 0
    for edit in inverse:
        forward.append(TextEdit(edit.start + shift, edit.new, edit.old))
        shift += len(edit.new) - len(edit.old)
    return tuple(forward)
