"""Read schema.org JobPosting data (the <script type="application/ld+json"> block
most job pages carry). Not a source.
"""

from __future__ import annotations

import json
import re

from bs4 import BeautifulSoup

from ..models import Job
from ..textutil import html_to_text, one_line

_TYPES = {
    "FULL_TIME": "Full time", "PART_TIME": "Part time", "CONTRACTOR": "Contract", "CONTRACT": "Contract",
    "TEMPORARY": "Temporary", "INTERN": "Internship", "INTERNSHIP": "Internship", "VOLUNTEER": "Volunteer",
    "PER_DIEM": "Per diem", "OTHER": "",
}
_UNITS = {"YEAR": "year", "MONTH": "month", "WEEK": "week", "DAY": "day", "HOUR": "hour"}


def _walk(node):
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        if "@graph" in node:
            yield from _walk(node["@graph"])


def find_posting(page: str | BeautifulSoup) -> dict | None:
    """The first JobPosting object on the page, or None."""
    soup = page if isinstance(page, BeautifulSoup) else BeautifulSoup(page, "lxml")
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text()
        if not raw or "JobPosting" not in raw:
            continue
        try:
            data = json.loads(raw, strict=False)
        except ValueError:
            continue
        for node in _walk(data):
            kind = node.get("@type")
            if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
                return node
    return None


def _money(n) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return str(n)
    return f"{n:,.0f}" if n == int(n) else f"{n:,.2f}"


def posting_salary(posting: dict) -> str:
    base = posting.get("baseSalary")
    if not isinstance(base, dict):
        return ""
    currency = base.get("currency") or ""
    value = base.get("value")
    unit = ""
    if isinstance(value, dict):
        unit = _UNITS.get(str(value.get("unitText", "")).upper(), "")
        low, high, exact = value.get("minValue"), value.get("maxValue"), value.get("value")
        if low and high and low != high:
            amount = f"{_money(low)} - {_money(high)}"
        elif low or high or exact:
            amount = _money(low or high or exact)
        else:
            return ""
    elif value:
        amount = _money(value)
    else:
        return ""
    return one_line(f"{currency} {amount}" + (f" per {unit}" if unit else ""))


def posting_location(posting: dict) -> tuple[str, str]:
    """(location text, country) from jobLocation; several places are joined with " / "."""
    places = posting.get("jobLocation") or []
    if isinstance(places, dict):
        places = [places]
    texts: list[str] = []
    country = ""
    for place in places:
        address = place.get("address") if isinstance(place, dict) else None
        if isinstance(address, str):
            texts.append(address)
            continue
        if not isinstance(address, dict):
            continue
        c = address.get("addressCountry")
        if isinstance(c, dict):
            c = c.get("name")
        country = country or (c or "")
        bits = [address.get("addressLocality"), address.get("addressRegion")]
        text = ", ".join(dict.fromkeys(b for b in bits if b))
        if text and text not in texts:
            texts.append(text)
    return " / ".join(texts), str(country or "")


def apply_posting(job: Job, posting: dict | None) -> bool:
    """Fill the job from a JobPosting. Listing values already set are kept. True if a JD was found."""
    if not posting:
        return False
    text = html_to_text(posting.get("description"))
    if len(text) > len(job.description):
        job.description = text
    if not job.posted and posting.get("datePosted"):
        job.posted = posting["datePosted"]
    if not job.job_type:
        kind = posting.get("employmentType")
        kinds = kind if isinstance(kind, list) else re.split(r"[,/]", str(kind or ""))
        labels = [_TYPES.get(str(k).strip().upper(), str(k).strip().replace("_", " ").capitalize()) for k in kinds]
        job.job_type = ", ".join(dict.fromkeys(l for l in labels if l))
    if not job.salary:
        job.salary = posting_salary(posting)
    place, country = posting_location(posting)
    job.location = job.location or place
    job.country = job.country or country
    org = posting.get("hiringOrganization")
    if isinstance(org, dict):
        job.company_url = job.company_url or one_line(org.get("sameAs") or org.get("url"))
    if not job.company and isinstance(org, dict):
        job.company = one_line(org.get("name"))
    if str(posting.get("jobLocationType", "")).upper() == "TELECOMMUTE":
        job.remote = True
        allowed = posting.get("applicantLocationRequirements")
        if isinstance(allowed, dict):
            allowed = [allowed]
        if isinstance(allowed, list):
            areas = [one_line(x.get("name")) for x in allowed if isinstance(x, dict) and x.get("name")]
            if areas:
                job.location = ", ".join(areas)
                job.country = ""
    return bool(text)
