"""PII sanitizer tool.

Detection combines two layers:

* **Algorithms** — deterministic regex/checksum recognizers from Presidio
  (emails, phone numbers, credit cards, SSNs, IBANs, IPs, ...) plus the custom
  secret/API-key recognizers in :mod:`companion_ai.tools.pii.recognizers`.
* **Model** — spaCy NER for entities that have no fixed shape (people,
  organizations, locations).

Anonymization is handled locally in :mod:`companion_ai.tools.pii.anonymize`.
"""

from .engine import PiiSanitizer
from .anonymize import Mode, anonymize, MODES

__all__ = ["PiiSanitizer", "Mode", "anonymize", "MODES"]
