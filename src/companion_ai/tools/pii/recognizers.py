"""Custom pattern recognizers — the deterministic "algorithm" layer.

Presidio ships recognizers for common PII (email, phone, credit card, SSN,
IBAN, IP, crypto wallet, ...). These add the secrets you also never want to
paste into an LLM: cloud credentials, API keys, and private-key blocks.

Each recognizer is a pure regex matcher and needs no NLP model, so it can be
unit-tested in isolation.
"""

from __future__ import annotations

from presidio_analyzer import Pattern, PatternRecognizer

# Entity types emitted by the custom layer.
API_KEY = "API_KEY"
PRIVATE_KEY = "PRIVATE_KEY"
ADDRESS = "ADDRESS"
CONTACT = "CONTACT"

# Outlook / mail-client contact shape: a display name followed by an
# angle-bracketed address, e.g.  Marie Dubois <marie.dubois@acme.com>
# or the reversed quoted form  "Smith, John" <john.smith@acme.com>.
# These appear in From/To/Cc lines and signatures with a very stable shape.
# Matching the whole construct (name + address) as one entity gives a single
# clean token and absorbs the name spaCy might otherwise mis-handle.
# No '.' in the trailing class, so a name can't swallow a sentence boundary
# like "Paris." and merge across it into the next clause.
_NAME_WORD = r"[A-Za-zÀ-ÿ][\wÀ-ÿ'-]*"
_DISPLAY_NAME = rf'(?:"[^"\n]{{1,80}}"|{_NAME_WORD}(?:,?\s+{_NAME_WORD}){{0,3}})'
_ANGLE_EMAIL = r"<\s*[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\s*>"
_CONTACT = rf"{_DISPLAY_NAME}\s*{_ANGLE_EMAIL}"

_CONTACT_PATTERNS: list[tuple[str, str, float]] = [
    # Max score: a validated email also scores 1.0, and at equal scores overlap
    # resolution keeps the longer span — so the whole "Name <email>" contact
    # wins and absorbs the email + name it contains.
    ("outlook_contact", _CONTACT, 1.0),
]

# Street addresses. spaCy catches the city (GPE -> LOCATION) but not the street
# line or postal code, so we match those with regex. Both layouts are covered:
#   US:     "123 Main Street, Springfield, IL 62704"  (number, name, suffix)
#   French: "42 Rue de Rivoli, 75001 Paris"           (number, type, name)
# A leading house number is required, which keeps false positives low.
_STREET_SUFFIX = (
    r"Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Lane|Ln|Drive|Dr|Court|Ct|"
    r"Place|Pl|Way|Highway|Hwy|Parkway|Pkwy|Circle|Cir|Square|Sq|Terrace|Trail"
)
_FRENCH_TYPE = (
    r"Rue|Avenue|Av|Bd|Boulevard|All[ée]e|Impasse|Chemin|Place|Quai|Cours|Route|Voie"
)
# US: number + name words + suffix, then optional ", City, ST 12345".
_US_ADDRESS = (
    r"\b\d{1,6}\s+(?:[A-Za-z0-9.'#-]+\s+){0,5}"
    r"(?:" + _STREET_SUFFIX + r")\b\.?"
    r"(?:,?\s+[A-Za-z.'-]+){0,3}"      # optional city words
    r"(?:,?\s+[A-Z]{2})?"              # optional 2-letter state
    r"(?:,?\s+\d{5}(?:-\d{4})?)?"       # optional ZIP
)
# French: number (+bis/ter) + type + name, then optional "75001 City".
_FR_ADDRESS = (
    r"\b\d{1,4}(?:\s*(?:bis|ter))?,?\s+"
    r"(?:" + _FRENCH_TYPE + r")\s+[A-Za-zÀ-ÿ0-9'-]+(?:\s+[A-Za-zÀ-ÿ0-9'-]+){0,4}"
    r"(?:,?\s+\d{4,5}\s+[A-Za-zÀ-ÿ'-]+(?:\s+[A-Za-zÀ-ÿ'-]+){0,2})?"
)

# (name, regex, score) grouped per entity type. Scores are high because these
# patterns are specific enough that a match is almost certainly a real secret.
_API_KEY_PATTERNS: list[tuple[str, str, float]] = [
    ("openai_key", r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b", 0.9),
    ("anthropic_key", r"\bsk-ant-[A-Za-z0-9_-]{20,}\b", 0.95),
    ("aws_access_key", r"\b(?:AKIA|ASIA|AGPA|AIDA)[0-9A-Z]{16}\b", 0.9),
    ("github_token", r"\bgh[pousr]_[A-Za-z0-9]{36,}\b", 0.95),
    ("google_api_key", r"\bAIza[0-9A-Za-z_-]{35}\b", 0.9),
    ("slack_token", r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b", 0.9),
    ("stripe_key", r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{20,}\b", 0.95),
    ("jwt", r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b", 0.7),
]

_PRIVATE_KEY_PATTERNS: list[tuple[str, str, float]] = [
    (
        "private_key_block",
        r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----",
        0.95,
    ),
]


def _recognizer(
    entity: str, specs: list[tuple[str, str, float]], language: str = "en"
) -> PatternRecognizer:
    patterns = [Pattern(name=name, regex=regex, score=score) for name, regex, score in specs]
    return PatternRecognizer(
        supported_entity=entity,
        name=f"{entity.lower()}_recognizer",
        patterns=patterns,
        supported_language=language,
    )


# Score above spaCy's 0.85 so a full address span wins overlap resolution and
# absorbs the city/state it contains (which NER would otherwise tag separately).
_ADDRESS_PATTERNS: list[tuple[str, str, float]] = [
    ("us_street_address", _US_ADDRESS, 0.9),
    ("french_street_address", _FR_ADDRESS, 0.9),
]


def _address_recognizer(language: str = "en") -> PatternRecognizer:
    import re

    patterns = [
        Pattern(name=name, regex=regex, score=score)
        for name, regex, score in _ADDRESS_PATTERNS
    ]
    return PatternRecognizer(
        supported_entity=ADDRESS,
        name="address_recognizer",
        patterns=patterns,
        supported_language=language,
        global_regex_flags=re.IGNORECASE | re.MULTILINE | re.UNICODE,
    )


def _contact_recognizer(language: str = "en") -> PatternRecognizer:
    import re

    patterns = [
        Pattern(name=name, regex=regex, score=score)
        for name, regex, score in _CONTACT_PATTERNS
    ]
    return PatternRecognizer(
        supported_entity=CONTACT,
        name="contact_recognizer",
        patterns=patterns,
        supported_language=language,
        global_regex_flags=re.MULTILINE | re.UNICODE,
    )


def build_custom_recognizers(language: str = "en") -> list[PatternRecognizer]:
    """Return the custom recognizers to register for ``language``.

    The patterns (keys, addresses, contacts) are language-agnostic, so the same
    set is registered per supported language with its ``supported_language`` set.
    """
    return [
        _recognizer(API_KEY, _API_KEY_PATTERNS, language),
        _recognizer(PRIVATE_KEY, _PRIVATE_KEY_PATTERNS, language),
        _address_recognizer(language),
        _contact_recognizer(language),
    ]


# Entity types contributed by this module, for inclusion in the default set.
CUSTOM_ENTITIES: tuple[str, ...] = (API_KEY, PRIVATE_KEY, ADDRESS, CONTACT)
