"""Unit tests for the pure anonymization layer (no spaCy required)."""

from companion_ai.tools.pii.anonymize import (
    Mode,
    Span,
    anonymize,
    resolve_overlaps,
)


def test_redact_replaces_with_placeholder():
    text = "Email me at a@b.com"
    spans = [Span("EMAIL_ADDRESS", 12, 19, 0.9)]

    result = anonymize(text, spans, Mode.REDACT)

    assert result.text == "Email me at [REDACTED]"
    assert result.counts == {"EMAIL_ADDRESS": 1}


def test_label_mode_uses_entity_type():
    text = "Call John now"
    spans = [Span("PERSON", 5, 9, 0.85)]

    result = anonymize(text, spans, Mode.LABEL)

    assert result.text == "Call <PERSON> now"


def test_token_mode_is_consistent_per_value():
    text = "John emailed Jane, then John replied to Jane"
    spans = [
        Span("PERSON", 0, 4, 0.9),    # John
        Span("PERSON", 13, 17, 0.9),  # Jane
        Span("PERSON", 24, 28, 0.9),  # John
        Span("PERSON", 40, 44, 0.9),  # Jane
    ]

    result = anonymize(text, spans, Mode.TOKEN)

    # Same person -> same token; relationships are preserved.
    assert result.text == "<PERSON_1> emailed <PERSON_2>, then <PERSON_1> replied to <PERSON_2>"
    assert result.counts == {"PERSON": 4}


def test_mask_uses_minimum_width():
    text = "id x"
    spans = [Span("PERSON", 3, 4, 0.9)]  # single char value

    result = anonymize(text, spans, Mode.MASK)

    assert result.text == "id ••••"  # padded to the minimum mask width


def test_hash_is_stable_and_irreversible():
    spans = [Span("EMAIL_ADDRESS", 0, 9, 0.9)]

    first = anonymize("a@b.co.uk", spans, Mode.HASH)
    second = anonymize("a@b.co.uk", spans, Mode.HASH)

    assert first.text == second.text
    assert first.text.startswith("<EMAIL_ADDRESS:")
    assert "a@b.co.uk" not in first.text


def test_resolve_overlaps_prefers_higher_score():
    # Two detectors flag overlapping spans; keep the more confident one.
    low = Span("LOCATION", 0, 5, 0.4)
    high = Span("PERSON", 0, 8, 0.9)

    kept = resolve_overlaps([low, high])

    assert kept == [high]


def test_no_spans_returns_original_text():
    result = anonymize("nothing to see here", [], Mode.TOKEN)

    assert result.text == "nothing to see here"
    assert result.total == 0
