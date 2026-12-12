from __future__ import annotations

import json
from urllib.parse import quote, urlencode

from ..models import Job, Query
from ..textutil import html_to_text
from .base import Blocked, Context, Source

BASE = "https://www.foundit.in"
PER_PAGE = 15


def _money(lo: dict | None, hi: dict | None) -> str:
    a = (lo or {}).get("absoluteValue") or 0
    b = (hi or {}).get("absoluteValue") or 0
    cur = (lo or {}).get("currency") or (hi or {}).get("currency") or ""
    if not a and not b:
        return ""
    return f"{cur} {a:,.0f} - {b:,.0f} a year".strip()


class Foundit(Source):
    """foundit.in (formerly Monster India), read through a real browser."""

    name = "foundit"
    label = "Foundit (Monster)"
    home = BASE
    coverage = "India"
    kind = "browser"
    note = "Needs Google Chrome or Edge on the machine."

    def _page(self, ctx: Context):
        page = getattr(ctx, "_fi_page", None)
        if page is None:
            page = ctx.browser.new_page()
            ctx._fi_page = page
        return page

    def search(self, q: Query, ctx: Context):
        page = self._page(ctx)
        params = {"query": q.keyword}
        if q.city:
            params["locations"] = q.city
        if q.days:
            params["jobFreshness"] = q.days
        if q.experience is not None:
            years = int(q.experience)
            params["experienceRanges"] = f"{years}~{years}"  # Foundit's own experience filter
        bucket = ctx.browser.capture(page, "/middleware/jobsearch")
        resp = page.goto(f"{BASE}/srp/results?{urlencode(params)}", wait_until="domcontentloaded")
        if resp and resp.status in (401, 403, 429):
            raise Blocked(f"HTTP {resp.status}")
        if not ctx.browser.wait_for(bucket, page, seconds=20):
            raise Blocked("the results did not load (block page)")
        data = json.loads(bucket[0][1])
        start = 0
        while not ctx.stopped:
            found = (data or {}).get("jobSearchResponse") or {}
            rows = found.get("data") or []
            if not rows:
                return
            for row in rows:
                lo = (row.get("minimumExperience") or {}).get("years")
                hi = (row.get("maximumExperience") or {}).get("years")
                where = row.get("locations") or ""
                yield Job(
                    title=row.get("title", ""),
                    company=row.get("companyName", ""),
                    location=where,
                    country="India" if row.get("channelName") == "India" else "",
                    url=BASE + (row.get("jdUrl") or f"/job/{row.get('jobId')}"),
                    posted=row.get("createdAt") or row.get("updatedAt", ""),
                    salary="" if row.get("hideSalary") else _money(row.get("minimumSalary"), row.get("maximumSalary")),
                    experience=f"{lo}-{hi} years" if lo is not None and hi is not None else "",
                    job_type=", ".join(row.get("employmentTypes") or []),
                    remote="remote" in where.lower() or "work from home" in where.lower(),
                    extra={"id": row.get("jobId"), "skills": row.get("skills", "")},
                )
            total = ((found.get("meta") or {}).get("paging") or {}).get("total") or 0
            start += PER_PAGE
            if start >= total:
                return
            page.wait_for_timeout(500)
            # same request the page makes when you scroll to the next page
            more = {"sort": 1, "limit": PER_PAGE, "start": start, **{k: quote(str(v)) for k, v in params.items()}}
            status, data = ctx.browser.fetch_json(page, f"/middleware/jobsearch?{urlencode(more)}")
            if status != 200 or not data:
                ctx.log(f"stopped at result {start}: HTTP {status}")
                return

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        page = self._page(ctx)
        page.wait_for_timeout(300)
        status, data = ctx.browser.fetch_json(page, f"/middleware/jobdetail/{job.extra['id']}")
        if status in (401, 403, 429):
            raise Blocked(f"HTTP {status}")
        detail = (data or {}).get("jobDetailResponse") or {}
        text = html_to_text(detail.get("description"))
        if job.extra.get("skills"):
            text += "\n\nSkills: " + job.extra["skills"]
        job.description = text
        if not job.job_type:
            job.job_type = ", ".join(detail.get("jobTypes") or [])
