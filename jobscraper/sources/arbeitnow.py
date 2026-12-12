from __future__ import annotations

import html

from ..models import Job, Query
from ..textutil import html_to_text, keyword_matches
from .base import Context, Source


class Arbeitnow(Source):
    name = "arbeitnow"
    label = "Arbeitnow"
    home = "https://www.arbeitnow.com"
    coverage = "Europe"
    delay = 1.0
    note = "Mostly Germany and nearby countries; the feed has no keyword search."

    api = "https://www.arbeitnow.com/api/job-board-api"
    max_pages = 3  # 300 jobs a page, newest first

    def search(self, q: Query, ctx: Context):
        for page in range(1, self.max_pages + 1):
            data = ctx.get_json(self.api, params={"page": page}, timeout=60)
            jobs = data.get("data") or []
            for item in jobs:
                title = item.get("title") or ""
                if not keyword_matches(q.keyword, title, " ".join(item.get("tags") or [])):
                    continue
                created = item.get("created_at")
                yield Job(
                    title=title,
                    company=item.get("company_name") or "",
                    location=item.get("location") or "",
                    url=item.get("url") or "",
                    # The description arrives HTML-escaped ("&lt;p&gt;").
                    description=html_to_text(html.unescape(item.get("description") or "")),
                    posted=created or "",
                    job_type=", ".join(item.get("job_types") or []),
                    remote=bool(item.get("remote")),
                )
            if not jobs or not (data.get("links") or {}).get("next"):
                break
