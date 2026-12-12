"""Helpers shared by the India job-board sources (not a source itself)."""

from __future__ import annotations

import math
import re

from ..textutil import norm

_STOP = {"a", "an", "the", "and", "or", "of", "in", "for", "to", "jobs", "job", "at"}


def loosely_relevant(keyword: str, *texts: str | None, stem: bool = False) -> bool:
    """True when most words of the keyword appear in the texts.

    For boards whose own search returns loosely related posts. One or two
    words: all must appear. Three or more: about 60% must.

    stem=True compares on word stems, so "developer" finds "development" and
    "accountant" finds "accounts". Use it only against short text (titles):
    against a whole description it lets too much through.
    """
    words = [w for w in norm(keyword).split() if w not in _STOP]
    if not words:
        return True
    hay = " " + norm(" ".join(t for t in texts if t)) + " "
    if stem:
        words = [w if len(w) <= 5 else w[: max(5, len(w) - 3)] for w in words]
    hits = sum(1 for w in words if re.search(rf"(?<![a-z0-9]){re.escape(w)}", hay))
    need = len(words) if len(words) <= 2 else math.ceil(len(words) * 0.6)
    return hits >= need


def inr(amount) -> str:
    """1500000 -> "₹15,00,000" (Indian digit grouping)."""
    try:
        n = int(float(amount))
    except (TypeError, ValueError):
        return ""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"₹{s}"
