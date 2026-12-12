"""Talent.com: a worldwide job search engine with one site per country (public pages)."""

from __future__ import annotations

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import html_to_text, one_line
from ._countries import country_code, country_name
from .base import Context, Source

_SPECIAL = {"us": "www", "gb": "uk"}
_SITES = {"in", "us", "gb", "ca", "au", "nz", "de", "fr", "nl", "sg", "ae", "sa", "qa", "ie", "za", "br", "mx",
          "es", "it", "pl", "at", "be", "ch", "se", "my", "ph", "id", "hk", "jp", "pk"}


def _text(node, selector: str) -> str:
    el = node.select_one(selector)
    return one_line(el.get_text(" ", strip=True)) if el else ""


class Talent(Source):
    name = "talent"
    label = "Talent.com"
    home = "https://www.talent.com"
    coverage = "Global"
    delay = 0.6

    def search(self, q: Query, ctx: Context):
        code = country_code(q)
        if code not in _SITES:
            ctx.log(f"no Talent.com site for {country_name(code)}; skipping")
            return
        base = f"https://{_SPECIAL.get(code, code)}.talent.com"
        seen: set[str] = set()
        for page in range(1, 40):
            params = {"k": q.keyword, "l": q.city, "p": page}
            r = ctx.get(f"{base}/jobs", params=params)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "lxml")
            fresh = 0
            for card in soup.select("div[data-new-id]"):
                job_id = card.get("data-new-id", "")
                title = _text(card, "h2")
                if not job_id or not title or job_id in seen:
                    continue
                seen.add(job_id)
                fresh += 1
                when = card.select_one("time[datetime]")
                snippet = _text(card, "[class*=JobCard_description], [class*=JobCard_snippet], [class*=escription]")
                tags = [one_line(t.get_text()) for t in card.select("[class*=tagsJob] svg title")]
                location = _text(card, "[class*=JobCard_location]")
                yield Job(
                    title=title,
                    company=_text(card, "[class*=JobCard_company]"),
                    location=location,
                    country=country_name(code),
                    url=f"{base}/view?id={job_id}",
                    posted=when["datetime"] if when else "",
                    salary=", ".join(t for t in tags if any(c.isdigit() for c in t)),
                    job_type=", ".join(
                        t for t in tags if t and "remote" not in t.lower() and not any(c.isdigit() for c in t)
                    ),
                    remote=any("remote" in t.lower() for t in tags) or "remote" in location.lower(),
                    description="" if q.details else snippet,
                    extra={"snippet": snippet},
                )
            if not fresh:
                return

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        snippet = job.extra.get("snippet", "")
        try:
            r = ctx.get(job.url)
            if r.status_code == 200:
                soup = BeautifulSoup(r.text, "lxml")
                box = (
                    soup.select_one("[class*=jobDescriptionContainer]")
                    or soup.select_one("[class*=jobDescriptionWrapper]")
                    or soup.select_one("[class*=jdContentWrapper]")
                )
                if box:
                    for heading in box.find_all(["h2", "h3"], limit=1):
                        if one_line(heading.get_text()).lower() == "job description":
                            heading.decompose()
                    job.description = html_to_text(str(box))
        finally:
            if len(job.description) < len(snippet):
                job.description = snippet
