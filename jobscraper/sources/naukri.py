from __future__ import annotations

import json
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import html_to_text, slug
from .base import Blocked, Context, Source

BASE = "https://www.naukri.com"


class Naukri(Source):
    """Naukri.com. Opens the public search pages in a real browser and reads
    the results the page itself loads."""

    name = "naukri"
    label = "Naukri"
    home = BASE
    coverage = "India"
    kind = "browser"
    note = "Needs Google Chrome or Edge on the machine."

    def _page(self, ctx: Context):
        page = getattr(ctx, "_nk_page", None)
        if page is None:
            page = ctx.browser.new_page()
            ctx._nk_page = page
        return page

    def _url(self, q: Query, page_no: int) -> str:
        path = f"{slug(q.keyword)}-jobs"
        if q.city:
            path += f"-in-{slug(q.city)}"
        if page_no > 1:
            path += f"-{page_no}"
        params = {"k": q.keyword}
        if q.city:
            params["l"] = q.city
        if q.days:
            params["jobAge"] = q.days
        if q.experience is not None:
            params["experience"] = int(q.experience)  # Naukri's own experience filter
        return f"{BASE}/{path}?{urlencode(params)}"

    def search(self, q: Query, ctx: Context):
        page = self._page(ctx)
        bucket = ctx.browser.capture(page, "/jobapi/v3/search")
        page_no = 1
        while not ctx.stopped and page_no <= 40:
            del bucket[:]
            resp = page.goto(self._url(q, page_no), wait_until="domcontentloaded")
            if resp and resp.status in (401, 403, 429):
                raise Blocked(f"HTTP {resp.status}")
            if not ctx.browser.wait_for(bucket, page, seconds=20):
                if page_no == 1:
                    raise Blocked("the results did not load (captcha or block page)")
                return
            try:
                data = json.loads(bucket[-1][1])
            except ValueError:
                return
            rows = data.get("jobDetails") or []
            if not rows:
                return
            for row in rows:
                labels = {p.get("type"): p.get("label", "") for p in row.get("placeholders") or []}
                where = labels.get("location", "")
                salary = labels.get("salary", "")
                yield Job(
                    title=row.get("title", ""),
                    company=row.get("companyName", ""),
                    location=where,
                    country="India",
                    url=BASE + row.get("jdURL", ""),
                    posted=row.get("createdDate") or row.get("footerPlaceholderLabel", ""),
                    salary="" if salary.lower() == "not disclosed" else salary,
                    experience=labels.get("experience", "") or row.get("experienceText", ""),
                    remote="remote" in where.lower(),
                    apply_url=row.get("applyRedirectUrl") or "",
                    # the listing only has a two-line teaser; enrich() gets the full JD
                    extra={"id": row.get("jobId", ""), "teaser": row.get("jobDescription", ""),
                           "skills": row.get("tagsAndSkills", "")},
                )
            if page_no * 20 >= int(data.get("noOfJobs") or 0):
                return
            page_no += 1

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        page = self._page(ctx)
        bucket = ctx.browser.capture(page, f"/jobapi/v4/job/{job.extra.get('id')}")
        page.goto(job.url, wait_until="domcontentloaded")
        text = ""
        if ctx.browser.wait_for(bucket, page, seconds=10):
            try:
                detail = json.loads(bucket[-1][1]).get("jobDetails") or {}
                text = html_to_text(detail.get("description"))
                kinds = detail.get("employmentType") or ""
                if kinds:
                    job.job_type = kinds
                skills = ", ".join(
                    s.get("label", "") for group in (detail.get("keySkills") or {}).values()
                    if isinstance(group, list) for s in group if isinstance(s, dict)
                )
                if skills:
                    text += "\n\nKey skills: " + skills
            except ValueError:
                pass
        if not text:
            node = BeautifulSoup(page.content(), "lxml").select_one('[class*="dang-inner-html"]')
            if node:
                text = html_to_text(str(node))
        if not text:
            text = html_to_text(job.extra.get("teaser"))
            if job.extra.get("skills"):
                text += "\n\nKey skills: " + job.extra["skills"]
        job.description = text
