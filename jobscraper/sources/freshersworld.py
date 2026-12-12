"""Freshersworld: entry-level jobs in India, read from the public listing pages."""

from __future__ import annotations

import json
import re

from bs4 import BeautifulSoup

from ..location import aliases
from ..models import Job, Query
from ..textutil import html_to_text, norm, one_line, slug
from .base import Context, Source

PAGE = 20
MAX_PAGES = 20


class Freshersworld(Source):
    name = "freshersworld"
    label = "Freshersworld"
    home = "https://www.freshersworld.com"
    coverage = "India"
    note = "Mostly fresher / entry-level roles"

    def _first_page(self, q: Query, ctx: Context):
        kw = slug(q.keyword)
        cities = [slug(a) for a in aliases(q.city)] if q.city else [""]
        for city in dict.fromkeys(cities):
            path = f"{kw}-jobs-in-{city}" if city else f"{kw}-jobs"
            r = ctx.get(f"{self.home}/jobs/jobsearch/{path}")
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "lxml")
            if soup.select(".job-container[job_display_url]"):
                return soup
        return None

    def _job(self, card) -> Job | None:
        url = card.get("job_display_url") or ""
        title_tag = card.select_one(".seo_title")
        if not url or not title_tag:
            return None
        for extra in title_tag.select(".title_less, .title_more"):
            extra.decompose()
        title = one_line(title_tag.get_text(" ", strip=True))
        # "Software Tester Jobs Opening in Web Axis at BTM, Bangalore" -> "Software Tester"
        title = re.split(r"\s+Jobs?\s+Opening\s+in\s+", title, maxsplit=1, flags=re.I)[0].strip()
        company = card.select_one(".company-name")
        loc = card.select_one(".job-location")
        exp = card.select_one(".experience")
        posted = card.select_one(".ago-text")
        salary = ""
        for q_tag in card.select(".qualifications"):
            text = one_line(q_tag.get_text(" ", strip=True))
            if re.search(r"\d", text) and re.search(r"monthly|yearly|annum|month|year", text, re.I):
                salary = text
                break
        location = one_line(loc.get_text(" ", strip=True)).replace(" ,", ",") if loc else ""
        return Job(
            title=title,
            company=one_line(company.get_text(" ", strip=True)) if company else "",
            location=location,
            country="India",
            url=url,
            posted=one_line(posted.get_text()) + " ago" if posted and "ago" not in posted.get_text() else (one_line(posted.get_text()) if posted else ""),
            salary=salary,
            experience=one_line(exp.get_text(" ", strip=True)) if exp else "",
        )

    def search(self, q: Query, ctx: Context):
        soup = self._first_page(q, ctx)
        if soup is None:
            return
        # the pager links carry the search id: /<slug>/<id>?&limit=20&offset=20
        pager = None
        for a in soup.select(".pagination a[href]"):
            if "offset=" in a["href"]:
                pager = a["href"]
                break
        seen: set[str] = set()
        words = [w for w in norm(q.keyword).split() if len(w) > 1 and w not in ("jobs", "job", "and", "the", "for")]
        for page in range(MAX_PAGES):
            if ctx.stopped:
                return
            if page:
                if not pager:
                    return
                url = re.sub(r"offset=\d+", f"offset={page * PAGE}", pager)
                if url.startswith("/"):
                    url = self.home + url
                r = ctx.get(url)
                if r.status_code != 200:
                    return
                soup = BeautifulSoup(r.text, "lxml")
            cards = soup.select(".job-container[job_display_url]")
            fresh = 0
            for card in cards:
                job = self._job(card)
                if job and job.url not in seen:
                    seen.add(job.url)
                    fresh += 1
                    # the site pads results with unrelated posts: ask for at
                    # least one word of the keyword in the title
                    title = f" {norm(job.title)} "
                    if not words or any(f" {w}" in title for w in words):
                        yield job
            if not fresh:
                return

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        r = ctx.get(job.url)
        if r.status_code != 200:
            return
        soup = BeautifulSoup(r.text, "lxml")
        text = ""
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(tag.string or "", strict=False)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                text = html_to_text(data.get("description") or "")
                if data.get("datePosted"):
                    job.posted = str(data["datePosted"])[:10]
                if data.get("employmentType") and not job.job_type:
                    job.job_type = str(data["employmentType"]).replace("_", " ").title()
                break
        box = soup.select_one(".job-desc")
        if box and len(text) < 200:
            text = html_to_text(str(box))
        if text:
            job.description = text
