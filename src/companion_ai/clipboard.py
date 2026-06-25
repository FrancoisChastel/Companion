"""Thin clipboard wrapper around pyperclip (pbcopy/pbpaste on macOS)."""

from __future__ import annotations

import pyperclip


def read_clipboard() -> str:
    """Return clipboard text, or an empty string if it holds no text."""
    try:
        return pyperclip.paste() or ""
    except pyperclip.PyperclipException:
        return ""


def write_clipboard(text: str) -> bool:
    """Write ``text`` to the clipboard. Returns ``False`` if the OS refused."""
    try:
        pyperclip.copy(text)
        return True
    except pyperclip.PyperclipException:
        return False
