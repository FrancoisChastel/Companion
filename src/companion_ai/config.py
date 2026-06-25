"""Persisted user settings, stored as JSON under ~/.config/companion_ai/.

Settings are treated immutably: loaders return a fresh dict and ``save_config``
writes a new file. Nothing here imports the heavy ML stack.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .tools.pii.anonymize import Mode
from .tools.pii.engine import DEFAULT_ENTITIES, DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES

CONFIG_DIR = Path.home() / ".config" / "companion_ai"
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "mode": Mode.TOKEN.value,
    "language": DEFAULT_LANGUAGE,
    "entities": list(DEFAULT_ENTITIES),
    "score_threshold": 0.4,
}


def _coerce(raw: dict[str, Any]) -> dict[str, Any]:
    """Merge stored values over defaults, dropping unknown keys."""
    merged = {**DEFAULT_CONFIG, **{k: raw[k] for k in DEFAULT_CONFIG if k in raw}}
    # Guard against corrupted values.
    if merged["mode"] not in {m.value for m in Mode}:
        merged["mode"] = DEFAULT_CONFIG["mode"]
    if merged["language"] not in SUPPORTED_LANGUAGES:
        merged["language"] = DEFAULT_CONFIG["language"]
    if not isinstance(merged["entities"], list) or not merged["entities"]:
        merged["entities"] = list(DEFAULT_CONFIG["entities"])
    return merged


def load_config() -> dict[str, Any]:
    """Return the saved config merged over defaults (never raises on bad files)."""
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return dict(DEFAULT_CONFIG)
    if not isinstance(raw, dict):
        return dict(DEFAULT_CONFIG)
    return _coerce(raw)


def save_config(config: dict[str, Any]) -> dict[str, Any]:
    """Persist ``config`` (after coercion) and return the stored copy."""
    clean = _coerce(config)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(clean, indent=2), encoding="utf-8")
    return clean


def with_value(config: dict[str, Any], key: str, value: Any) -> dict[str, Any]:
    """Return a new config dict with one key changed (immutable update)."""
    return {**config, key: value}
