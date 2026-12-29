from __future__ import annotations

from ..models import Job, Query
from ..textutil import html_to_text, norm
from ._remote import places_text, salary_text
from .base import Context, Source

_COUNTRY_NAMES = {
    "usa": "United States", "us": "United States", "america": "United States",
    "united states of america": "United States",
    "uk": "United Kingdom", "great britain": "United Kingdom", "england": "United Kingdom",
    "uae": "United Arab Emirates",
}


class Himalayas(Source):
    name = "himalayas"
    label = "Himalayas"
    home = "https://himalayas.app"
    coverage = "Remote"
    remote_only = True
    delay = 0.8

    api = "https://himalayas.app/jobs/api/search"
    max_pages = 6  # 20 jobs a page

    def _page(self, ctx: Context, keyword: str, country: str | None, page: int):
        params = {"q": keyword, "page": page}
        if country:
            params["country"] = country
        r = ctx.get(self.api, params=params)
        if r.status_code == 400:  # "Invalid country"
            return None
        r.raise_for_status()
        return r.json().get("jobs") or []

    def search(self, q: Query, ctx: Context):
        # The site can filter by country (not city). Use the last part of the
        # location as the country when the site accepts it.
        guesses = [p for p in (*reversed(q.region_parts), q.city) if p][:2]
        country, first = None, None
        for guess in guesses:
            name = _COUNTRY_NAMES.get(norm(guess), guess)
            first = self._page(ctx, q.keyword, name, 1)
            if first is not None:
                country = name
                break
        if first is None:
            first = self._page(ctx, q.keyword, None, 1) or []
        page, jobs = 1, first
        while jobs:
            for item in jobs:
                places = item.get("locationRestrictions") or []
                low, high = item.get("minSalary"), item.get("maxSalary")
                yield Job(
                    title=item.get("title") or "",
                    company=item.get("companyName") or "",
                    # No restriction listed means the job is open to any country.
                    location=places_text(places, q) if places else "Worldwide",
                    url=item.get("guid") or item.get("applicationLink") or "",
                    apply_url=item.get("applicationLink") or "",
                    company_url=item.get("companyWebsite") or "",
                    description=html_to_text(item.get("description") or item.get("excerpt")),
                    posted=item.get("pubDate") or "",
                    salary=salary_text(low, high, item.get("currency"), item.get("salaryPeriod"))
                    if (low or high) else "",
                    job_type=item.get("employmentType") or "",
                    experience=", ".join(item.get("seniority") or []),
                    remote=True,
                )
            page += 1
            if page > self.max_pages or len(jobs) < 20:
                break
            jobs = self._page(ctx, q.keyword, country, page) or []
