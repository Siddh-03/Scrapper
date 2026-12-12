"""WorkIndia: entry-level and blue/grey-collar jobs, from the public city pages."""

from __future__ import annotations

import json

from bs4 import BeautifulSoup

from ..location import aliases
from ..models import Job, Query
from ..textutil import html_to_text, norm, one_line, slug
from .base import Context, Source


class WorkIndia(Source):
    name = "workindia"
    label = "WorkIndia"
    home = "https://www.workindia.in"
    coverage = "India"
    note = "Entry-level and blue-collar roles; newest 20 per search; phone numbers need the WorkIndia app"

    def search(self, q: Query, ctx: Context):
        kw = slug(q.keyword)
        cities = [slug(a) for a in aliases(q.city)] if q.city else ["india"]
        words = [w for w in norm(q.keyword).split() if len(w) > 2 and w not in ("jobs", "job", "and", "the", "for")]
        seen: set[str] = set()
        for city in dict.fromkeys(cities):
            if ctx.stopped:
                return
            r = ctx.get(f"{self.home}/{kw}-jobs-in-{city}/")
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "lxml")
            cards = [h2.find_parent("section") for h2 in soup.select("section h2 a[href*='/jobs/']")]
            for card in cards:
                if card is None:
                    continue
                link = card.select_one("h2 a[href]")
                url = link["href"]
                if url in seen:
                    continue
                seen.add(url)

                def field(cls: str) -> str:
                    tag = card.select_one(f".{cls}")
                    return one_line(tag.get_text(" ", strip=True)) if tag else ""

                title = one_line(link.get_text(" ", strip=True))
                category = field("JobTypeDetail")
                # the site maps keywords to broad categories; keep only posts
                # whose title or category has every word asked for (matched on
                # the first 6 letters, so "accountant" finds "Accounts")
                hay = f" {norm(title)} {norm(category)} "
                if words and not all(f" {w[:6]}" in hay for w in words):
                    continue
                salary = card.select_one("h2")
                salary = salary.find_next_sibling("div") if salary else None
                posted = field("JobPostedOnDetail").replace("Posted on:", "").strip()
                if posted.count("/") == 2:  # 12/12/2026 -> 2026-12-12
                    d, m, y = posted.split("/")
                    posted = f"{y}-{m.zfill(2)}-{d.zfill(2)}"
                location = field("LocationDetail")
                yield Job(
                    title=title,
                    company=field("CompanyDetail"),
                    location=location,
                    country="India",
                    url=url,
                    posted=posted,
                    salary=one_line(salary.get_text(" ", strip=True)) if salary else "",
                    experience=field("ExperienceDetail"),
                    remote="work from home" in title.lower(),
                )
            if cards:
                return

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        r = ctx.get(job.url)
        if r.status_code != 200:
            return
        soup = BeautifulSoup(r.text, "lxml")
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(tag.string or "", strict=False)
            except ValueError:
                continue
            if not (isinstance(data, dict) and data.get("@type") == "JobPosting"):
                continue
            parts = [html_to_text(data.get("description") or "")]
            if data.get("responsibilities"):
                parts.append("Responsibilities: " + html_to_text(str(data["responsibilities"])))
            skills = data.get("skills")
            if skills:
                parts.append("Skills: " + (", ".join(skills) if isinstance(skills, list) else str(skills)))
            job.description = "\n\n".join(p for p in parts if p)
            if data.get("employmentType"):
                job.job_type = str(data["employmentType"]).replace("_", " ").title()
            return
