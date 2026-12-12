"""Dice: US technology jobs (public search pages)."""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import one_line
from ._countries import detect_country, is_country
from ._ld import apply_posting, find_posting
from .base import Context, Source

BASE = "https://www.dice.com"
_DAYS = ((1, "ONE"), (3, "THREE"), (7, "SEVEN"))


class Dice(Source):
    name = "dice"
    label = "Dice"
    home = BASE
    coverage = "USA"
    delay = 0.6
    note = "Tech jobs; runs only for US locations."

    def search(self, q: Query, ctx: Context):
        if q.city and detect_country(q) != "us":
            ctx.log("only covers the USA; skipping (add the country, e.g. 'Austin, USA')")
            return
        seen: set[str] = set()
        for page in range(1, 40):
            params: dict = {"q": q.keyword, "page": page}
            if q.city:
                # "Austin, TX" searches better than "Austin"; pass what the user typed minus the country
                parts = [q.city, *[p for p in q.region_parts if not is_country(p)]]
                params["location"] = ", ".join(parts[:2])
            if q.days:
                posted = next((v for d, v in _DAYS if d >= q.days), "")
                if posted:
                    params["filters.postedDate"] = posted
            r = ctx.get(f"{BASE}/jobs", params=params)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "lxml")
            fresh = 0
            for card in soup.select("[data-testid=job-card]"):
                guid = card.get("data-job-guid", "")
                link = card.select_one("[data-testid=job-search-job-detail-link]")
                if not guid or not link or guid in seen:
                    continue
                seen.add(guid)
                fresh += 1
                company = card.select_one("[data-testid=job-card-company-name]")
                # "Jersey City, New Jersey • Today"
                line = ""
                for p in card.find_all("p"):
                    text = one_line(p.get_text(" "))
                    if "•" in text and not p.get("id"):
                        line = text
                        break
                place, _, when = line.partition("•")
                kind = card.select_one("#employmentType-label")
                pay = card.select_one("#salary-label")
                place = one_line(place)
                yield Job(
                    title=one_line(link.get_text(" ")),
                    company=one_line(company.get_text(" ")) if company else "",
                    location=place,
                    country="United States",
                    url=f"{BASE}/job-detail/{guid}",
                    posted=one_line(when),
                    job_type=one_line(kind.get_text(" ")) if kind else "",
                    salary=one_line(pay.get_text(" ")) if pay else "",
                    remote=bool(re.search(r"\bremote\b", place, re.I)),
                )
            if not fresh:
                return

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        r = ctx.get(job.url)
        if r.status_code == 200:
            apply_posting(job, find_posting(r.text))
