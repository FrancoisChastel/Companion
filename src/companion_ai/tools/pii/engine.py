"""Detection engine: Presidio analyzer + spaCy NER + custom recognizers.

The analyzer is built lazily and cached, because loading the spaCy model takes
a few seconds — we want the menu bar to appear instantly and warm up in the
background.
"""

from __future__ import annotations

from .anonymize import Mode, SanitizeResult, Span, anonymize
from .recognizers import CUSTOM_ENTITIES, build_custom_recognizers

# spaCy model per supported language. Both load into one analyzer.
DEFAULT_MODELS: dict[str, str] = {
    "en": "en_core_web_lg",
    "fr": "fr_core_news_md",
}
SUPPORTED_LANGUAGES: tuple[str, ...] = tuple(DEFAULT_MODELS)
DEFAULT_LANGUAGE = "en"

# Sensible default entity set. Presidio's predefined recognizers plus the custom
# secret recognizers. DATE_TIME and URL are intentionally excluded by default —
# they are usually safe to keep and removing them tends to mangle useful text.
DEFAULT_ENTITIES: tuple[str, ...] = (
    "PERSON",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "CREDIT_CARD",
    "US_SSN",
    "US_BANK_NUMBER",
    "US_DRIVER_LICENSE",
    "US_PASSPORT",
    "IBAN_CODE",
    "IP_ADDRESS",
    "LOCATION",
    "ORGANIZATION",
    "NRP",
    "MEDICAL_LICENSE",
    "CRYPTO",
    *CUSTOM_ENTITIES,
)


class PiiSanitizer:
    """Detect and anonymize PII in free text, fully on-device.

    A single analyzer loads every configured language model, so switching
    languages at call time is free (no rebuild).
    """

    def __init__(self, models: dict[str, str] | None = None) -> None:
        self._models = models or DEFAULT_MODELS
        self._analyzer = None  # built on first use

    def _build_analyzer(self):
        from presidio_analyzer import AnalyzerEngine
        from presidio_analyzer.nlp_engine import NlpEngineProvider

        provider = NlpEngineProvider(
            nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [
                    {"lang_code": lang, "model_name": model}
                    for lang, model in self._models.items()
                ],
            }
        )
        analyzer = AnalyzerEngine(
            nlp_engine=provider.create_engine(),
            supported_languages=list(self._models),
        )
        # Register the custom regex recognizers for every language.
        for lang in self._models:
            for recognizer in build_custom_recognizers(language=lang):
                analyzer.registry.add_recognizer(recognizer)
        return analyzer

    @property
    def analyzer(self):
        if self._analyzer is None:
            self._analyzer = self._build_analyzer()
        return self._analyzer

    def warm_up(self) -> None:
        """Force-load the model. Call from a background thread at startup."""
        _ = self.analyzer

    @property
    def is_ready(self) -> bool:
        return self._analyzer is not None

    def detect(
        self,
        text: str,
        language: str = DEFAULT_LANGUAGE,
        entities: tuple[str, ...] | list[str] | None = None,
        score_threshold: float = 0.4,
    ) -> list[Span]:
        """Return detected PII spans for the given ``language`` ('en' or 'fr')."""
        if not text:
            return []
        if language not in self._models:
            language = DEFAULT_LANGUAGE
        wanted = list(entities) if entities else list(DEFAULT_ENTITIES)
        results = self.analyzer.analyze(
            text=text,
            language=language,
            entities=wanted,
            score_threshold=score_threshold,
        )
        return [
            Span(entity_type=r.entity_type, start=r.start, end=r.end, score=r.score)
            for r in results
        ]

    def sanitize(
        self,
        text: str,
        language: str = DEFAULT_LANGUAGE,
        mode: Mode = Mode.TOKEN,
        entities: tuple[str, ...] | list[str] | None = None,
        score_threshold: float = 0.4,
    ) -> SanitizeResult:
        """Detect PII in ``text`` and return the anonymized result."""
        spans = self.detect(
            text, language=language, entities=entities, score_threshold=score_threshold
        )
        return anonymize(text, spans, mode=mode)
