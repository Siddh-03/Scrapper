"""Small text helpers shared by all sources."""

from __future__ import annotations

import html as _html
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

from bs4 import BeautifulSoup

_BLOCK_TAGS = ("p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section")


def html_to_text(markup: str | None) -> str:
    """HTML (or plain text) -> readable plain text with line breaks kept."""
    if not markup:
        return ""
    markup = str(markup)
    if "<" not in markup:
        return clean_text(_html.unescape(markup))
    soup = BeautifulSoup(markup, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    for li in soup.find_all("li"):
        li.insert(0, "- ")
    for tag in soup.find_all(_BLOCK_TAGS):
        tag.insert_before("\n")
        tag.append("\n")
    # nested blocks pile up newlines; one line break per block reads best
    return clean_text(re.sub(r"\n\s*\n+", "\n", soup.get_text()))


def clean_text(text: str | None) -> str:
    """Collapse spaces, keep at most one blank line between paragraphs."""
    if not text:
        return ""
    text = str(text).replace("\r", "\n").replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def one_line(text: str | None) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def norm(text: str | None) -> str:
    """Lowercase, no accents, punctuation to spaces. For comparing, not showing."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9+#]+", " ", text).strip()


_STOP = {"a", "an", "the", "and", "or", "of", "in", "for", "to", "jobs", "job", "at"}


def keyword_matches(keyword: str, *texts: str | None) -> bool:
    """True when every meaningful word of the keyword appears in the texts.

    For sources that return a whole feed and have no search of their own.
    "qa engineer" matches "Senior QA Automation Engineer".
    """
    words = [w for w in norm(keyword).split() if w not in _STOP]
    if not words:
        return True
    hay = " " + norm(" ".join(t for t in texts if t)) + " "
    return all(re.search(rf"(?<![a-z0-9]){re.escape(w)}", hay) for w in words)


_AGO = re.compile(r"(\d+)\+?\s*(minute|min|hour|hr|day|week|month|year|d|h|w|mo|m|y)s?\b", re.I)


def parse_posted(value) -> str:
    """Anything date-like -> "YYYY-MM-DD". Unknown text comes back unchanged.

    Handles epoch seconds/milliseconds, ISO strings, "3 days ago", "Today",
    "Just now", "30+ days ago", "12 Dec 2026".
    """
    if value is None or value == "":
        return ""
    today = datetime.now(timezone.utc).date()
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
        n = float(value)
        if n > 1e11:
            n /= 1000
        if n > 1e8:
            return datetime.fromtimestamp(n, timezone.utc).date().isoformat()
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()[:10]
    text = one_line(value)
    low = text.lower()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", text)
    if m:
        return m.group(1)
    if any(w in low for w in ("just now", "today", "few hours", "moments ago", "just posted")):
        return today.isoformat()
    if "yesterday" in low:
        return (today - timedelta(days=1)).isoformat()
    m = _AGO.search(low)
    if m and ("ago" in low or "posted" in low or len(low) < 14):
        n, unit = int(m.group(1)), m.group(2).lower()
        days = {
            "minute": 0, "min": 0, "hour": 0, "hr": 0, "h": 0, "m": 0,
            "day": n, "d": n, "week": 7 * n, "w": 7 * n,
            "month": 30 * n, "mo": 30 * n, "year": 365 * n, "y": 365 * n,
        }[unit]
        return (today - timedelta(days=days)).isoformat()
    for fmt in ("%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d-%m-%Y", "%d/%m/%Y",
                "%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%d %b, %Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    return text


def is_iso_date(text: str) -> bool:
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", text or ""))


def slug(text: str) -> str:
    """"QA Engineer" -> "qa-engineer" (for sites with keyword-in-url searches)."""
    return re.sub(r"[^a-z0-9]+", "-", norm(text)).strip("-")
