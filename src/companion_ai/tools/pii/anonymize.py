"""Local anonymization of detected PII spans.

This is deliberately independent of the detection engine: it takes the spans
Presidio found and rewrites the text. Keeping it pure (no spaCy, no network)
makes the replacement strategies trivial to unit-test.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import Enum

# A minimum mask width so a short value can't be guessed from its length.
_MIN_MASK_WIDTH = 4
_MASK_CHAR = "•"  # bullet
_HASH_LEN = 8


class Mode(str, Enum):
    """How a detected span is rewritten."""

    TOKEN = "token"      # <PERSON_1>, <PERSON_2> — consistent per distinct value
    LABEL = "label"      # <PERSON> — type only, no numbering
    REDACT = "redact"    # [REDACTED]
    MASK = "mask"        # bullet run of (at least) the original length
    HASH = "hash"        # <PERSON:ab12cd34> — stable, irreversible


# Stable order for menus and docs.
MODES: tuple[Mode, ...] = (Mode.TOKEN, Mode.LABEL, Mode.REDACT, Mode.MASK, Mode.HASH)

MODE_DESCRIPTIONS: dict[Mode, str] = {
    Mode.TOKEN: "Consistent tokens (keeps relationships, best for LLMs)",
    Mode.LABEL: "Type labels only",
    Mode.REDACT: "Remove entirely",
    Mode.MASK: "Mask characters",
    Mode.HASH: "Stable irreversible hash",
}


@dataclass(frozen=True)
class Span:
    """A detected PII span. Mirrors the fields we need from Presidio results."""

    entity_type: str
    start: int
    end: int
    score: float = 1.0


@dataclass(frozen=True)
class SanitizeResult:
    """Outcome of an anonymization pass."""

    text: str
    counts: dict[str, int]  # entity_type -> number of spans replaced

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def _overlaps(a: Span, b: Span) -> bool:
    return a.start < b.end and b.start < a.end


def resolve_overlaps(spans: list[Span]) -> list[Span]:
    """Drop overlapping spans, preferring higher score then longer match.

    Detectors frequently flag the same text more than once (e.g. a name caught
    by NER and a substring caught by a pattern). We keep the most confident,
    widest span and discard anything that intersects it.
    """
    ranked = sorted(spans, key=lambda s: (-s.score, -(s.end - s.start), s.start))
    chosen: list[Span] = []
    for span in ranked:
        if not any(_overlaps(span, kept) for kept in chosen):
            chosen.append(span)
    return sorted(chosen, key=lambda s: s.start)


def _replacement(
    entity_type: str,
    value: str,
    mode: Mode,
    counters: dict[str, int],
    mapping: dict[tuple[str, str], str],
) -> str:
    if mode is Mode.REDACT:
        return "[REDACTED]"
    if mode is Mode.LABEL:
        return f"<{entity_type}>"
    if mode is Mode.MASK:
        return _MASK_CHAR * max(_MIN_MASK_WIDTH, len(value))
    if mode is Mode.HASH:
        digest = hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()[:_HASH_LEN]
        return f"<{entity_type}:{digest}>"

    # Mode.TOKEN — assign a stable number per distinct value of each type.
    key = (entity_type, value.strip().lower())
    token = mapping.get(key)
    if token is None:
        counters[entity_type] = counters.get(entity_type, 0) + 1
        token = f"<{entity_type}_{counters[entity_type]}>"
        mapping[key] = token
    return token


def anonymize(text: str, spans: list[Span], mode: Mode = Mode.TOKEN) -> SanitizeResult:
    """Return ``text`` with every (non-overlapping) span rewritten per ``mode``."""
    chosen = resolve_overlaps(spans)
    out: list[str] = []
    cursor = 0
    counters: dict[str, int] = {}
    mapping: dict[tuple[str, str], str] = {}
    counts: dict[str, int] = {}

    for span in chosen:
        out.append(text[cursor:span.start])
        original = text[span.start:span.end]
        out.append(_replacement(span.entity_type, original, mode, counters, mapping))
        counts[span.entity_type] = counts.get(span.entity_type, 0) + 1
        cursor = span.end
    out.append(text[cursor:])

    return SanitizeResult(text="".join(out), counts=counts)
