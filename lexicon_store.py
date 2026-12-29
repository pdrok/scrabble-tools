"""Shared lookup keys and read-only access for the imported word lists."""

import sqlite3
from contextlib import closing
from pathlib import Path
from unicodedata import normalize as unicode_normalize

LEXICON_DATABASE = Path(__file__).resolve().with_name("lexicons.sqlite")
_TURKIC_I = str.maketrans({"I": "ı", "İ": "i"})


def normalize(text, locale):
    """NFC and one-to-one lowercase, without compatibility or accent folding."""
    if text.isascii() and locale != "tr":
        return text.lower()
    text = unicode_normalize("NFC", text)
    if text.islower():
        return text
    if locale == "tr" and ("I" in text or "İ" in text):
        text = text.translate(_TURKIC_I)
    lowered = text.lower()
    if len(lowered) != len(text) or "Σ" in text:
        # Use context-independent keys; an expanding mapping is not a tile mapping.
        lowered = "".join(lower if len(lower := char.lower()) == 1 else char for char in text)
    return unicode_normalize("NFC", lowered)


def open_store(path=LEXICON_DATABASE):
    """Return a context manager that closes, and never creates or writes, the database."""
    return closing(sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True))
