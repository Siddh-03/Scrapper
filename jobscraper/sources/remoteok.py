from __future__ import annotations

import json

from ..models import Job, Query
from ..textutil import html_to_text, keyword_matches
from ._remote import salary_text
from .base import Context, Source


class RemoteOK(Source):
    name = "remoteok"
    label = "Remote OK"
    home = "https://remoteok.com"
    coverage = "Remote"
    remote_only = True
    delay = 1.0
    note = "Latest posts only; the feed has no keyword search."

    api = "https://remoteok.com/api"

    def _feed(self, ctx: Context, params: dict | None = None) -> list[dict]:
        r = ctx.get(self.api, params=params, headers={"Accept": "application/json"})
        r.raise_for_status()
        data = json.loads(r.content.decode("utf-8", errors="replace"))
        # The first element is the API's legal notice, not a job.
        return [item for item in data if isinstance(item, dict) and item.get("position")]

    def search(self, q: Query, ctx: Context):
        seen: set[str] = set()
        words = [w for w in q.keyword.lower().split() if len(w) > 1]
        # The main feed is the newest ~100 jobs; a tag feed digs a bit deeper.
        feeds = [None] + ([{"tag": words[-1]}] if words else [])
        for n, params in enumerate(feeds):
            try:
                items = self._feed(ctx, params)
            except Exception as e:
                if n == 0:
                    raise
                ctx.log(f"tag feed not read: {type(e).__name__}")
                continue
            for item in items:
                key = str(item.get("id") or item.get("url"))
                if key in seen:
                    continue
                seen.add(key)
                title = item.get("position") or ""
                # Title only: the site's tags are automatic and too loose to trust.
                if not keyword_matches(q.keyword, title):
                    continue
                yield Job(
                    title=title,
                    company=item.get("company") or "",
                    location=item.get("location") or "",
                    url=item.get("url") or item.get("apply_url") or "",
                    apply_url=item.get("apply_url") or "",
                    description=html_to_text(item.get("description")),
                    posted=item.get("date") or item.get("epoch") or "",
                    salary=salary_text(item.get("salary_min"), item.get("salary_max"), "USD", "year"),
                    remote=True,
                )
