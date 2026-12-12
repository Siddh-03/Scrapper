from __future__ import annotations

from ..models import Job, Query
from ..textutil import html_to_text, keyword_matches
from .base import Context, Source


class Remotive(Source):
    name = "remotive"
    label = "Remotive"
    home = "https://remotive.com"
    coverage = "Remote"
    remote_only = True
    note = "Public feed is small and delayed by 24 hours."

    def search(self, q: Query, ctx: Context):
        # One request per search: Remotive asks for only a few calls a day.
        data = ctx.get_json(
            "https://remotive.com/api/remote-jobs", params={"search": q.keyword, "limit": 200}
        )
        for item in data.get("jobs") or []:
            title = item.get("title") or ""
            tags = " ".join(item.get("tags") or [])
            # The feed's own search is loose, so check the title ourselves.
            if not keyword_matches(q.keyword, title, tags, item.get("category")):
                continue
            yield Job(
                title=title,
                company=item.get("company_name") or "",
                location=item.get("candidate_required_location") or "",
                url=item.get("url") or "",
                description=html_to_text(item.get("description")),
                posted=item.get("publication_date") or "",
                salary=item.get("salary") or "",
                job_type=(item.get("job_type") or "").replace("_", " "),
                remote=True,
            )
