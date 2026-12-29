"""Work out how many years of experience a job asks for, and whether yours fits."""

from __future__ import annotations

import re

from .models import Job

_NUM = r"(\d{1,2}(?:\.\d)?)"
_YRS = r"(?:years?|yrs?|yr)\b"
_RANGE = re.compile(rf"{_NUM}\s*\+?\s*(?:-|–|—|to)\s*{_NUM}\s*\+?\s*{_YRS}", re.I)
_PLUS = re.compile(rf"{_NUM}\s*(\+|plus|or more)?\s*{_YRS}", re.I)
_UPTO = re.compile(rf"(?:up\s?to|upto|max(?:imum)?|less than|under)\s*{_NUM}\s*{_YRS}", re.I)
_MONTHS = re.compile(r"(\d{1,2})\s*\+?\s*(?:(?:-|–|to)\s*(\d{1,2})\s*)?months?\b", re.I)
_FRESHER = re.compile(r"\b(fresher|freshers|no experience|trainee|intern(ship)?)\b", re.I)

# In a description the number must sit next to the word "experience" (or a
# "minimum ..." phrase), so "founded 20 years ago" is not read as a requirement.
_JD_PATTERNS = [
    re.compile(rf"{_NUM}\s*\+?\s*(?:-|–|—|to)\s*{_NUM}\s*\+?\s*{_YRS}(?:['’]s?)?\s*(?:of\s+)?(?:[\w/&-]+\s+){{0,4}}?(?:experience|exp)\b", re.I),
    re.compile(rf"(?:experience|exp)\b\s*(?:required|needed|level|range)?\s*(?:of|:|-|–|is)?\s*{_NUM}\s*\+?\s*(?:-|–|—|to)\s*{_NUM}\s*\+?\s*{_YRS}", re.I),
    re.compile(rf"{_NUM}\s*(?:\+|plus)?\s*{_YRS}(?:['’]s?)?\s*(?:of\s+)?(?:[\w/&-]+\s+){{0,4}}?(?:experience|exp)\b", re.I),
    re.compile(rf"(?:minimum|min\.?|at\s?least)\s*(?:of\s*)?{_NUM}\s*\+?\s*{_YRS}", re.I),
    re.compile(rf"(?:experience|exp)\b\s*(?:required|needed|level)?\s*(?:of|:|-|–|is)?\s*(?:minimum|min\.?|at\s?least)?\s*{_NUM}\s*\+?\s*{_YRS}", re.I),
]
_JD_MAX_YEARS = 15  # bigger numbers are nearly always "25 years in business"


def parse_range(text: str | None) -> tuple[float, float | None] | None:
    """An experience label -> (min years, max years or None for "and above").

    "2-7 Yrs" -> (2, 7)   "5+ years" -> (5, None)   "Fresher" -> (0, 1)
    "Upto 2 years" -> (0, 2)   "6 months" -> (0.5, None)   "Mid-Senior level" -> None
    """
    if not text:
        return None
    text = str(text)
    m = _RANGE.search(text)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        return (lo, hi) if hi >= lo else (lo, None)
    m = _UPTO.search(text)
    if m:
        return (0.0, float(m.group(1)))
    m = _PLUS.search(text)
    if m:
        return (float(m.group(1)), None)
    m = _MONTHS.search(text)
    if m:
        lo = int(m.group(1)) / 12
        if re.search(r"(?:up to|under|max(?:imum)?)\s*$", text[:m.start()], re.I):
            return (0, lo)
        hi = int(m.group(2)) / 12 if m.group(2) else None
        return (lo, hi if hi is not None and hi >= lo else None)
    if _FRESHER.search(text):
        return (0.0, 1.0)
    return None


def from_description(text: str | None) -> tuple[float, float | None] | None:
    """The first experience requirement written in a job description, if any."""
    if not text:
        return None
    best: tuple[int, tuple[float, float | None]] | None = None
    for pattern in _JD_PATTERNS:
        for m in pattern.finditer(text):
            nums = [float(g) for g in m.groups() if g]
            if not nums or nums[0] > _JD_MAX_YEARS:
                continue
            if re.match(r"\s+(?:of\s+)?(?:job security|warranty|leave|benefits|service|commitment|education|study)\b", text[m.end():], re.I):
                continue
            rng = (nums[0], nums[1]) if len(nums) > 1 and nums[1] >= nums[0] else (nums[0], None)
            if best is None or m.start() < best[0]:
                best = (m.start(), rng)
            break
    months = re.search(_MONTHS.pattern + r"(?:\s+of)?(?:\s+\w+){0,3}\s+experience\b", text, re.I)
    if months and (not best or months.start() < best[0]):
        return parse_range(months.group())
    return best[1] if best else None


def label(rng: tuple[float, float | None]) -> str:
    lo, hi = rng
    if any(n is not None and n * 10 != int(n * 10) for n in rng):
        start = round(lo * 12)
        return f"{start}+ months" if hi is None else f"{start}-{round(hi * 12)} months"
    f = lambda n: str(int(n)) if float(n).is_integer() else str(n)  # noqa: E731
    return f"{f(lo)}+ years" if hi is None else f"{f(lo)}-{f(hi)} years"


def required(job: Job, use_description: bool = True) -> tuple[float, float | None] | None:
    return parse_range(job.experience) or (from_description(job.description) if use_description else None)


def fits(job: Job, years: float | None, use_description: bool = True) -> bool:
    """True when the job suits someone with `years` of experience.

    A job that does not say what it needs always fits: the filter only removes
    jobs that clearly ask for more, or clearly cap below, what you have.
    """
    if years is None:
        return True
    rng = required(job, use_description)
    if rng is None:
        return True
    lo, hi = rng
    return lo <= years and (hi is None or years <= hi)
