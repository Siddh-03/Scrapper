"""Helpers shared by the remote-job boards (not a source itself)."""

from __future__ import annotations

import re

from ..location import place_in
from ..models import Query

_FLAGS = re.compile(r"[\U0001F1E6-\U0001F1FF\U0001F3F4\U000E0020-\U000E007F]")


def split_places(text: str | None) -> list[str]:
    """"🇩🇪 Germany, 🇪🇸 Spain, and 🇵🇱 Poland" -> ["Germany", "Spain", "Poland"]."""
    text = _FLAGS.sub("", str(text or ""))
    parts = re.split(r",\s*(?:and\s+)?|\s+and\s+(?=[A-Z])", text)
    out: list[str] = []
    for part in parts:
        part = re.sub(r"\s+", " ", part).strip(" ,;")
        if part and part not in out:
            out.append(part)
    return out


def places_text(places: list[str], q: Query, show: int = 6) -> str:
    """A list of allowed countries as one readable line.

    Short lists are shown whole. A long list (some boards name 100+ countries)
    is cut to a few names, with the ones the user asked about kept in front so
    the location filter still sees them.
    """
    places = [p for p in dict.fromkeys(str(p).strip() for p in places) if p]
    if len(places) <= show:
        return ", ".join(places)
    wanted = [p for p in (q.city, *q.region_parts) if p]
    first = [p for p in places if any(place_in(p, w) for w in wanted)]
    rest = [p for p in places if p not in first]
    shown = (first + rest)[: max(show, len(first))]
    return f"{', '.join(shown)} + {len(places) - len(shown)} more countries"


def salary_text(low=None, high=None, currency: str | None = "", period: str | None = "") -> str:
    """(90000, 120000, "USD", "yearly") -> "USD 90,000 - 120,000 / yearly"."""

    def num(value):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        return value if value > 0 else None

    low, high = num(low), num(high)
    if low is None and high is None:
        return ""
    if low is not None and high is not None and low != high:
        amount = f"{low:,.0f} - {high:,.0f}"
    else:
        amount = f"{(low if low is not None else high):,.0f}"
    text = f"{currency or ''} {amount}".strip()
    return f"{text} / {period}" if period else text
