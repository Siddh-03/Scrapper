"""Built In: tech and startup jobs, strongest in the USA, also covers tech hubs elsewhere."""

from __future__ import annotations

import html
import re

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import html_to_text, one_line
from ._countries import name_from_any
from ._ld import apply_posting, find_posting
from .base import Context, Source

BASE = "https://builtin.com"
_DAYS = ((1, 1), (3, 3), (7, 7), (30, 30))


def _after_icon(card, icon: str) -> str:
    """Text next to one of the card's small icons (location, pay, level...)."""
    i = card.select_one(f"i.{icon}")
    if not i:
        return ""
    box = i.find_parent("div")
    sibling = box.find_next_sibling() if box else None
    return one_line((sibling or i.parent).get_text(" "))


class BuiltIn(Source):
    name = "builtin"
    label = "Built In"
    home = BASE
    coverage = "Global"
    delay = 0.6
    note = "Tech and startup jobs."

    def search(self, q: Query, ctx: Context):
        seen: set[str] = set()
        for page in range(1, 40):
            params: dict = {"search": q.keyword, "page": page}
            if q.city:
                params["city"] = q.city
            if q.days:
                params["daysSinceUpdated"] = next((v for d, v in _DAYS if d >= q.days), 30)
            r = ctx.get(f"{BASE}/jobs", params=params)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "lxml")
            fresh = 0
            for card in soup.select("[data-id=job-card]"):
                link = card.select_one("a[data-id=job-card-title]")
                if not link or not link.get("href") or link["href"] in seen:
                    continue
                seen.add(link["href"])
                fresh += 1
                company = card.select_one("a[data-id=company-title]")
                # one place is printed; several hide in a tooltip ("7 Locations")
                place = _after_icon(card, "fa-location-dot")
                tip = card.select_one("span[aria-label='Job locations'][data-bs-title]")
                if tip:
                    places = re.findall(r">([^<>]+)<", html.unescape(tip["data-bs-title"]))
                    place = " / ".join(dict.fromkeys(one_line(p) for p in places if p.strip())) or place
                last = re.split(r"[,/]", place)[-1].strip() if place else ""
                country = name_from_any(last) if re.fullmatch(r"[A-Z]{2,3}", last) else ""
                mode = _after_icon(card, "fa-house-building")
                clock = card.select_one("i.fa-clock")
                when = one_line(clock.parent.get_text(" ")) if clock else ""
                snippet = card.select_one("div.collapse")
                yield Job(
                    title=one_line(link.get_text(" ")),
                    company=one_line(company.get_text(" ")) if company else "",
                    location=place,
                    country=country,
                    url=BASE + link["href"],
                    posted=re.sub(r"(?i)^reposted\s+", "", when),
                    salary=_after_icon(card, "fa-sack-dollar"),
                    experience=_after_icon(card, "fa-trophy"),
                    remote=mode.lower() == "remote",
                    description="" if q.details else (html_to_text(str(snippet)) if snippet else ""),
                    extra={"mode": mode},
                )
            if not fresh:
                return

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        r = ctx.get(job.url)
        if r.status_code == 200:
            apply_posting(job, find_posting(r.text))
