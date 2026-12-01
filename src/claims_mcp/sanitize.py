"""Output hygiene for free text that came from people (claim notes, descriptions).

Such text is data. We strip control characters, cap its length and escape
angle brackets so a note cannot close a tag or fake a system block when a
client splices results into a prompt. The tool descriptions also tell the model
that note text is untrusted. This is a hygiene layer, not a full defense against
prompt injection; that is tested separately.
"""

from __future__ import annotations

import re
import unicodedata

_CONTROL = re.compile(
    "[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f\\u200b-\\u200f\\u202a-\\u202e\\u2060-\\u2064\\ufeff]"
)


def clean_text(text: str, max_len: int = 2000) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = _CONTROL.sub("", text)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if len(text) > max_len:
        text = text[: max_len - 1] + "…"
    return text


def clean_input(text: str) -> str:
    """Normalize text a caller sends us (note bodies, reasons) before storing it."""
    text = unicodedata.normalize("NFKC", text)
    return _CONTROL.sub("", text).strip()
