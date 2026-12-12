from __future__ import annotations

from ..models import Job, Query
from ..textutil import html_to_text, keyword_matches
from .base import Context, Source


class WorkingNomads(Source):
    name = "workingnomads"
    label = "Working Nomads"
    home = "https://www.workingnomads.com"
    coverage = "Remote"
    remote_only = True
    note = "Latest posts only; the feed has no keyword search."

    def search(self, q: Query, ctx: Context):
        data = ctx.get_json("https://www.workingnomads.com/api/exposed_jobs/")
        for item in data or []:
            title = item.get("title") or ""
            tags = str(item.get("tags") or "").replace(",", " ")
            if not keyword_matches(q.keyword, title, tags, item.get("category_name")):
                continue
            yield Job(
                title=title,
                company=item.get("company_name") or "",
                location=item.get("location") or "",
                url=item.get("url") or "",
                description=html_to_text(item.get("description")),
                posted=item.get("pub_date") or "",
                remote=True,
            )
