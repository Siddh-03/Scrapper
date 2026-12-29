"""Shine.com: public search JSON, the same one the site's search page calls."""

from __future__ import annotations

from ..models import Job, Query
from ..textutil import html_to_text
from .base import Context, Source

API = "https://www.shine.com/api/v2/search/simple/"


class Shine(Source):
    name = "shine"
    label = "Shine"
    home = "https://www.shine.com"
    coverage = "India"

    def search(self, q: Query, ctx: Context):
        page = 1
        while not ctx.stopped:
            params = {"q": q.keyword, "page": page}
            if q.city:
                params["loc"] = q.city
            data = ctx.get_json(API, params=params, headers={"Accept": "application/json"})
            rows = data.get("results") or []
            if not rows:
                return
            for r in rows:
                slug = r.get("jSlug")
                if not slug or not r.get("jJT"):
                    continue
                places = r.get("jLoc") or []
                if isinstance(places, str):
                    places = [places]
                emails = [r["jRE"]] if r.get("jRE") and "@" in str(r["jRE"]) else []
                phones = [str(r["jRP"])] if r.get("jRP") else []
                yield Job(
                    title=r["jJT"],
                    company=r.get("jCName") or "",
                    location=", ".join(places),
                    country="India",
                    url=f"{self.home}/jobs/{slug}",
                    description=html_to_text(r.get("jJD") or r.get("jJDT") or ""),
                    posted=r.get("jPDate") or "",
                    salary=r.get("jSal") or "",
                    experience=r.get("jExp") or "",
                    company_url=r.get("cCDom") or "",
                    extra={"skills": r.get("jKwd") or ""},
                    emails=emails,
                    phones=phones,
                )
            if not data.get("next") or page >= int(data.get("num_pages") or 0):
                return
            page += 1
