from __future__ import annotations

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import html_to_text, keyword_matches
from ._remote import places_text, split_places
from .base import Context, Source


def _text(item, tag: str) -> str:
    node = item.find(tag)
    return node.get_text(strip=True) if node else ""


class WeWorkRemotely(Source):
    name = "weworkremotely"
    label = "We Work Remotely"
    home = "https://weworkremotely.com"
    coverage = "Remote"
    remote_only = True
    note = "Latest posts only; the feed has no keyword search."

    def search(self, q: Query, ctx: Context):
        r = ctx.get("https://weworkremotely.com/remote-jobs.rss", timeout=40)
        r.raise_for_status()
        soup = BeautifulSoup(r.content, "xml")
        for item in soup.find_all("item"):
            full = _text(item, "title")  # "Company: Job title"
            company, sep, title = full.partition(": ")
            if not sep:
                company, title = "", full
            if not keyword_matches(q.keyword, title, _text(item, "skills"), _text(item, "category")):
                continue
            # <country> lists the countries the job is limited to; when it is
            # empty the <region> ("Anywhere in the World", "USA Only") is all we have.
            countries = split_places(_text(item, "country"))
            location = places_text(countries, q) if countries else _text(item, "region")
            link = _text(item, "guid") or _text(item, "link").split("?")[0]
            yield Job(
                title=title,
                company=company,
                location=location,
                url=link,
                description=html_to_text(_text(item, "description")),
                posted=_text(item, "pubDate"),
                job_type=_text(item, "type"),
                remote=True,
            )
