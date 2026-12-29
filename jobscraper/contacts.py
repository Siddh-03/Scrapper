"""Pull contact emails and phone numbers out of a job description."""

from __future__ import annotations

import re

import tldextract

# Use the bundled list without any network lookups.
domain_parts = tldextract.TLDExtract(cache_dir=None, suffix_list_urls=())

_EMAIL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}")
# "name [at] company [dot] com" style
_EMAIL_OBFUSCATED = re.compile(
    r"([A-Za-z0-9][A-Za-z0-9._%+-]*)\s*[\[\(\{]\s*at\s*[\]\)\}]\s*([A-Za-z0-9-]+(?:\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*[A-Za-z0-9-]+)+)",
    re.I,
)
_BAD_EMAIL_TLD = {"png", "jpg", "jpeg", "gif", "svg", "webp", "css", "js"}
_BAD_EMAIL_HOST = ("example.", "sentry.", "wixpress.", "email.com", "domain.com", "yourcompany.")
_BAD_EMAIL_USER = ("noreply", "no-reply", "donotreply", "do-not-reply")

# +91 98765 43210, +1 (415) 555-0100, +44 20 7946 0958
_PHONE_INTL = re.compile(r"(?<![\w+])\+\d{1,3}[\s.-]?(?:\(?\d{1,5}\)?[\s.-]?){2,5}\d{2,4}(?!\d)")
# Indian mobile written bare: 98765 43210 / 9876543210 / 098765-43210
_PHONE_IN = re.compile(r"(?<![\d.,₹$-])0?[6-9]\d{4}[\s-]?\d{5}(?![\d,.]\d|\d)")
# any number that follows a contact word: "Call: 022-4567 8901", "WhatsApp 555 010 0199"
_PHONE_LABELLED = re.compile(
    r"(?:call|phone|mobile|mob|whats\s?app|contact(?:\s+(?:no|number|us|me|hr))?|tel|telephone|cell|ph)"
    r"\s*(?:no\.?|number|num|#)?\s*(?:us|me|hr)?\s*(?:at|on|is|[:\-–.@])?\s*"
    r"(\(?\+?\d[\d\s().-]{7,17}\d)",
    re.I,
)


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def extract_emails(text: str | None) -> list[str]:
    if not text:
        return []
    found = _EMAIL.findall(text)
    for user, host in _EMAIL_OBFUSCATED.findall(text):
        host = re.sub(r"\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*", ".", host, flags=re.I)
        found.append(f"{user}@{host}")
    out: list[str] = []
    for email in found:
        email = email.strip(".").lower()
        user, _, host = email.partition("@")
        parts = domain_parts(host)
        if not parts.domain or not parts.suffix or ".." in user or user.endswith("."):
            continue
        if any(part.startswith("-") or part.endswith("-") or len(part) > 63 for part in host.split(".")):
            continue
        if host.rsplit(".", 1)[-1] in _BAD_EMAIL_TLD:
            continue
        if any(b in host for b in _BAD_EMAIL_HOST) or any(user.startswith(b) for b in _BAD_EMAIL_USER):
            continue
        if email not in out:
            out.append(email)
    return out


def extract_phones(text: str | None) -> list[str]:
    if not text:
        return []
    candidates: list[str] = []
    for m in _PHONE_INTL.finditer(text):
        candidates.append(m.group(0))
    for m in _PHONE_LABELLED.finditer(text):
        candidates.append(m.group(1))
    for m in _PHONE_IN.finditer(text):
        candidates.append(m.group(0))
    out: list[str] = []
    seen: list[str] = []
    for raw in candidates:
        raw = re.sub(r"\s+", " ", raw).strip(" .-(")
        digits = _digits(raw)
        if not 8 <= len(digits) <= 15:
            continue
        if len(set(digits)) <= 2:  # 0000000000, 1111111111
            continue
        if re.fullmatch(r"(19|20)\d{2}\s*[-–]\s*(19|20)\d{2}", raw):  # 2019-2024
            continue
        key = digits[-10:]
        if key in seen:
            continue
        seen.append(key)
        out.append(raw)
    return out
