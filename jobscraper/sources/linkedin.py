from __future__ import annotations

import re
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import html_to_text, one_line
from .base import Blocked, Context, Source

BASE = "https://www.linkedin.com"
SEARCH = BASE + "/jobs-guest/jobs/api/seeMoreJobPostings/search"
DETAIL = BASE + "/jobs-guest/jobs/api/jobPosting/"
PER_PAGE = 10
MAX_START = 990


class LinkedIn(Source):
    """LinkedIn's public (signed-out) job search, read through a real browser."""

    name = "linkedin"
    label = "LinkedIn"
    home = "https://www.linkedin.com/jobs"
    coverage = "Global"
    kind = "browser"
    delay = 0.6
    note = "Public listings only; no login is used."

    def _page(self, ctx: Context):
        page = getattr(ctx, "_li_page", None)
        if page is None:
            page = ctx.browser.new_page()
            ctx._li_page = page
        return page

    def search(self, q: Query, ctx: Context):
        page = self._page(ctx)
        params = {"keywords": q.keyword}
        if q.location:
            params["location"] = q.location
        if q.days:
            params["f_TPR"] = f"r{q.days * 86400}"
        # The first page is opened normally; later pages are fetched from inside it.
        start, first = 0, True
        while start <= MAX_START and not ctx.stopped:
            url = f"{SEARCH}?{urlencode({**params, 'start': start})}"
            if first:
                resp = page.goto(url, wait_until="domcontentloaded")
                status, html = (resp.status if resp else 0), page.content()
                if status == 429:  # LinkedIn's rate limit often clears after a short pause
                    ctx.log("rate limited, waiting 8s and trying once more")
                    page.wait_for_timeout(8000)
                    resp = page.goto(url, wait_until="domcontentloaded")
                    status, html = (resp.status if resp else 0), page.content()
                first = False
            else:
                page.wait_for_timeout(int(self.delay * 1000))
                status, html = ctx.browser.fetch(page, url)
                if status == 429:
                    page.wait_for_timeout(6000)
                    status, html = ctx.browser.fetch(page, url)
            if status in (401, 403, 429, 999):
                if start == 0:
                    raise Blocked(f"HTTP {status}")
                ctx.log(f"stopped at result {start}: LinkedIn rate limit (HTTP {status})")
                return
            cards = BeautifulSoup(html, "lxml").select(".base-search-card")
            if not cards:
                return
            for card in cards:
                job = self._card(card)
                if job:
                    yield job
            if len(cards) < PER_PAGE:
                return
            start += PER_PAGE

    @staticmethod
    def _card(card) -> Job | None:
        title = card.select_one(".base-search-card__title")
        urn = str(card.get("data-entity-urn", ""))
        job_id = urn.split(":")[-1]
        if not title or not job_id.isdigit():
            return None
        company = card.select_one(".base-search-card__subtitle")
        location = card.select_one(".job-search-card__location")
        when = card.select_one("time")
        salary = card.select_one(".job-search-card__salary-info")
        loc_text = one_line(location.get_text()) if location else ""
        return Job(
            title=one_line(title.get_text()),
            company=one_line(company.get_text()) if company else "",
            location=loc_text,
            url=f"{BASE}/jobs/view/{job_id}",
            posted=(when.get("datetime") or one_line(when.get_text())) if when else "",
            salary=one_line(salary.get_text()) if salary else "",
            remote=bool(re.search(r"\bremote\b", f"{title.get_text()} {loc_text}", re.I)),
            extra={"id": job_id},
        )

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        page = self._page(ctx)
        page.wait_for_timeout(int(self.delay * 1000))
        status, html = ctx.browser.fetch(page, DETAIL + job.extra["id"])
        if status == 429:
            page.wait_for_timeout(8000)
            status, html = ctx.browser.fetch(page, DETAIL + job.extra["id"])
        if status != 200:
            raise Blocked(f"HTTP {status}")
        soup = BeautifulSoup(html, "lxml")
        body = soup.select_one(".show-more-less-html__markup") or soup.select_one(".description__text")
        if body:
            job.description = html_to_text(str(body))
        for item in soup.select(".description__job-criteria-item"):
            head = item.select_one(".description__job-criteria-subheader")
            value = item.select_one(".description__job-criteria-text")
            if not head or not value:
                continue
            key, val = one_line(head.get_text()).lower(), one_line(value.get_text())
            if key == "employment type":
                job.job_type = val
            elif key == "seniority level" and val.lower() != "not applicable":
                job.experience = val
        salary = soup.select_one(".compensation__salary")
        if salary and not job.salary:
            job.salary = one_line(salary.get_text())
        apply = soup.select_one("code#applyUrl")
        if apply:
            m = re.search(r'"(https?://[^"]+)"', apply.decode_contents())
            if m:
                job.apply_url = m.group(1)
