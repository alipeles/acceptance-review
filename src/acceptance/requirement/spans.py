"""Splitting mandate text into sentences, and comparing it whitespace-blind.

The claims stage (`claims.py`) builds one claim per sentence of a unit, and
synthesis (`synthesis.py`) compares text with its line breaks collapsed. Both
helpers live here.

They are what is left of the quotation machinery the per-requirement
decomposition used (#317): it offered each requirement's own sentences as the
only quotations a call could give, and matched the answer back to source
offsets. That path was removed at #466.

**Text is compared whitespace-normalised.** Task prose is hard-wrapped, so the
same sentence appears with a newline in one place and a space in another; a
character-for-character test would then fail on a property of the file's line
width.
"""

from __future__ import annotations

import re

from acceptance.source_ref import TextSpan

__all__ = [
    "normalise",
    "sentence_spans",
]

# A sentence ends at `.`, `?` or `!` followed by whitespace. Deliberately crude:
# a split that misfires on an abbreviation costs one claim cut in two, which
# synthesis can cite together, rather than text no claim holds.
_SENTENCE_BREAK = re.compile(r"(?<=[.?!])\s+")


def normalise(text: str) -> str:
    """Runs of whitespace collapsed to one space, ends trimmed."""
    return " ".join(text.split())


def sentence_spans(span: TextSpan) -> list[TextSpan]:
    """`span` split into its sentences, each with its own offsets into the source.

    Each piece is trimmed and its offsets moved with it, so
    `source[start:end] == text` holds for every piece exactly as it holds for
    `span`.

    A span with no sentence break comes back as one piece. A fragment that is
    only whitespace yields nothing.
    """
    pieces: list[TextSpan] = []
    cursor = 0
    for found in [*_SENTENCE_BREAK.finditer(span.text), None]:
        stop = len(span.text) if found is None else found.start()
        raw = span.text[cursor:stop]
        stripped = raw.strip()
        if stripped:
            leading = len(raw) - len(raw.lstrip())
            start = span.start + cursor + leading
            pieces.append(TextSpan(text=stripped, start=start, end=start + len(stripped)))
        if found is not None:
            cursor = found.end()
    return pieces
