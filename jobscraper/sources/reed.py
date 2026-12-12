"""Reed.co.uk: one of the largest UK job boards (public search pages)."""

from __future__ import annotations

import json

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import slug
from ._countries import detect_country
from ._ld import apply_posting, find_posting
from .base import Context, Source

BASE = "https://www.reed.co.uk"
_DAYS = ((1, "Today"), (3, "LastThreeDays"), (7, "LastWeek"), (14, "LastTwoWeeks"))


def _next_data(html: str) -> dict:
    tag = BeautifulSoup(html, "lxml").find("script", id="__NEXT_DATA__")
    return json.loads(tag.string) if tag and tag.string else {}


class Reed(Source):
    name = "reed"
    label = "Reed"
    home = BASE
    coverage = "UK"
    delay = 0.6
    note = "Runs only for UK locations."

    def search(self, q: Query, ctx: Context):
        if q.city and detect_country(q) != "gb":
            ctx.log("only covers the UK; skipping (add the country, e.g. 'Leeds, UK')")
            return
        path = f"/jobs/{slug(q.keyword)}-jobs" + (f"-in-{slug(q.city)}" if q.city else "")
        seen: set[int] = set()
        for page in range(1, 40):
            params: dict = {"pageno": page}
            if q.days:
                params["datecreatedoffset"] = next((v for d, v in _DAYS if d >= q.days), "LastTwoWeeks")
            r = ctx.get(BASE + path, params=params)
            if r.status_code == 404:
                return
            r.raise_for_status()
            results = (_next_data(r.text).get("props", {}).get("pageProps", {}).get("searchResults")) or {}
            rows = results.get("jobs") or []
            fresh = 0
            for row in rows:
                d = row.get("jobDetail") or {}
                job_id = d.get("jobId")
                if not job_id or job_id in seen or not d.get("jobTitle"):
                    continue
                seen.add(job_id)
                fresh += 1
                place = d.get("displayLocationName") or ""
                county = d.get("countyLocation") or ""
                low, high = d.get("salaryFrom"), d.get("salaryTo")
                salary = ""
                if low and high:
                    salary = f"£{low:,.0f} - £{high:,.0f}" if low != high else f"£{low:,.0f}"
                kinds = [k for flag, k in ((d.get("isFullTime"), "Full time"), (d.get("isPartTime"), "Part time")) if flag]
                snippet = d.get("jobDescriptionSnippet") or ""
                yield Job(
                    title=d["jobTitle"],
                    company=d.get("ouName") or row.get("profileName") or "",
                    location=place if not county or county.lower() in place.lower() else f"{place}, {county}",
                    country="United Kingdom",
                    url=BASE + (row.get("url") or f"/jobs/job/{job_id}"),
                    posted=d.get("displayDate") or d.get("dateCreated") or "",
                    salary=salary,
                    job_type=", ".join(kinds),
                    remote=str(d.get("workingOption", "")).lower() == "remote",
                    description="" if q.details else snippet,
                    extra={"snippet": snippet},
                )
            if not fresh:
                return

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        snippet = job.extra.get("snippet", "")
        salary, job.salary = job.salary, ""  # the job page states the pay period too
        try:
            r = ctx.get(job.url)
            if r.status_code == 200:
                apply_posting(job, find_posting(r.text))
        finally:
            job.salary = job.salary or salary
            if len(job.description) < len(snippet):
                job.description = snippet
