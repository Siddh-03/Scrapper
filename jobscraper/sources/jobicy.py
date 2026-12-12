from __future__ import annotations

from ..models import Job, Query
from ..textutil import html_to_text, keyword_matches, slug
from ._remote import salary_text
from .base import Context, Source


class Jobicy(Source):
    name = "jobicy"
    label = "Jobicy"
    home = "https://jobicy.com"
    coverage = "Remote"
    remote_only = True
    delay = 1.0

    api = "https://jobicy.com/api/jobs"
    page_size = 50

    def _pages(self, ctx: Context, params: dict, max_pages: int):
        cursor = None
        for _ in range(max_pages):
            r = ctx.get(self.api, params={**params, **({"cursor": cursor} if cursor else {})})
            if r.status_code == 400:  # e.g. a region the API does not know
                return
            r.raise_for_status()
            data = r.json()
            jobs = data.get("jobs") or []
            yield from jobs
            cursor = data.get("nextCursor")
            if not jobs or not cursor or not data.get("hasMore"):
                return

    def search(self, q: Query, ctx: Context):
        base = {"count": self.page_size, "tag": q.keyword}
        # Try the site's own region filter first (it knows regions and countries,
        # not cities), then the unfiltered list.
        places = [p for p in reversed(q.region_parts) if p] or ([q.city] if q.city else [])
        runs: list[tuple[dict, int]] = [({**base, "geo": slug(places[0])}, 2)] if places else []
        runs.append((base, 2))
        seen: set = set()
        for params, max_pages in runs:
            for item in self._pages(ctx, params, max_pages):
                if item.get("id") in seen:
                    continue
                seen.add(item.get("id"))
                title = item.get("jobTitle") or ""
                industry = " ".join(item.get("jobIndustry") or [])
                if not keyword_matches(q.keyword, title, industry):
                    continue
                geo = ", ".join(p.strip() for p in str(item.get("jobGeo") or "").split(",") if p.strip())
                yield Job(
                    title=title,
                    company=item.get("companyName") or "",
                    location=geo,
                    url=item.get("url") or "",
                    description=html_to_text(item.get("jobDescription") or item.get("jobExcerpt")),
                    posted=item.get("pubDate") or "",
                    salary=salary_text(
                        item.get("salaryMin"), item.get("salaryMax"),
                        item.get("salaryCurrency"), item.get("salaryPeriod"),
                    ),
                    job_type=", ".join(item.get("jobType") or []),
                    experience=item.get("jobLevel") or "",
                    remote=True,
                )
