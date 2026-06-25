"""Integration tests exercising the real Presidio + spaCy pipeline.

Skipped automatically when the spaCy model isn't installed, so the fast unit
suite still runs in environments without the model download.
"""

import pytest

from companion_ai.tools.pii.anonymize import Mode
from companion_ai.tools.pii.engine import PiiSanitizer


@pytest.fixture(scope="module")
def sanitizer():
    s = PiiSanitizer()
    try:
        s.warm_up()
    except Exception as exc:  # model not installed / import failure
        pytest.skip(f"spaCy model unavailable: {exc}")
    return s


def test_detects_and_tokenizes_mixed_pii(sanitizer):
    text = "Contact Sarah Connor at sarah@skynet.com or +1 415 555 0132."

    result = sanitizer.sanitize(text, mode=Mode.LABEL)

    assert "sarah@skynet.com" not in result.text
    assert "<EMAIL_ADDRESS>" in result.text
    assert "<PHONE_NUMBER>" in result.text
    assert "Sarah Connor" not in result.text


def test_api_key_is_caught_by_custom_layer(sanitizer):
    text = "Here is the key sk-ant-api03-ABCdef0123456789ABCdef0123 for the demo."

    result = sanitizer.sanitize(text, mode=Mode.LABEL)

    assert "sk-ant-api03" not in result.text
    assert "<API_KEY>" in result.text


def test_clean_text_is_unchanged(sanitizer):
    text = "The mitochondria is the powerhouse of the cell."

    result = sanitizer.sanitize(text)

    assert result.text == text
    assert result.total == 0


def test_french_detection(sanitizer):
    text = "Contactez Marie Dubois à marie.dubois@acme.fr, 42 Rue de Rivoli, 75001 Paris."

    result = sanitizer.sanitize(text, language="fr", mode=Mode.LABEL)

    assert "marie.dubois@acme.fr" not in result.text
    assert "Marie Dubois" not in result.text
    assert "Rue de Rivoli" not in result.text
    assert "<ADDRESS>" in result.text
