from __future__ import annotations

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import html_to_text, keyword_matches
from .base import Context, Source


def _text(item, tag: str) -> str:
    node = item.find(tag)
    return node.get_text(strip=True) if node else ""


class Jobspresso(Source):
    name = "jobspresso"
    label = "Jobspresso"
    home = "https://jobspresso.co"
    coverage = "Remote"
    remote_only = True

    def search(self, q: Query, ctx: Context):
        r = ctx.get(
            "https://jobspresso.co/",
            params={"feed": "job_feed", "search_keywords": q.keyword, "posts_per_page": 60},
            timeout=40,
        )
        r.raise_for_status()
        soup = BeautifulSoup(r.content, "xml")
        for item in soup.find_all("item"):
            title = _text(item, "title")
            # In this feed "job_type" holds the field (Engineer, Designer) and
            # "job_category" holds the contract type (Full Time, Contract).
            field = _text(item, "job_listing:job_type")
            if not keyword_matches(q.keyword, title, field):
                continue
            yield Job(
                title=title,
                company=_text(item, "job_listing:company"),
                location=_text(item, "job_listing:location"),
                url=_text(item, "link") or _text(item, "guid"),
                description=html_to_text(_text(item, "content:encoded") or _text(item, "description")),
                posted=_text(item, "pubDate"),
                salary=_text(item, "job_listing:salary"),
                job_type=_text(item, "job_listing:job_category"),
                remote=True,
            )
