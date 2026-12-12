"""Hacker News "Who is hiring?": the monthly thread where companies post jobs directly,
usually with a contact email. Read through the public HN search API (Algolia).
"""

from __future__ import annotations

import re

from ..models import Job, Query
from ..textutil import html_to_text, keyword_matches, one_line
from ._countries import mentions_place
from .base import Context, Source

API = "https://hn.algolia.com/api/v1/search_by_date"
_ROLE = re.compile(
    r"engineer|developer|scientist|designer|manager|\blead\b|analyst|architect|devops|\bsre\b|founding|head of|"
    r"\bintern\b|researcher|programmer|\bqa\b|tester|specialist|director|\broles?\b|positions|full[- ]?stack|"
    r"back[- ]?end|front[- ]?end|\bcto\b|\bvp\b",
    re.I,
)
_NOT_PLACE = re.compile(
    r"https?://|www\.|[$€£₹]|\d+\s?k\b|full[- ]?time|part[- ]?time|contract|equity|salary|visa|series [a-e]\b|"
    r"\bseed\b|\byc\b|@",
    re.I,
)
_PLACE_HINT = re.compile(r"remote|on[- ]?site|hybrid|in[- ]?office|in[- ]?person|worldwide|anywhere|relocat", re.I)
_NO_REMOTE = re.compile(r"no remote|not remote|non[- ]remote|on[- ]?site only|in[- ]?person only", re.I)


def _parse_header(header: str) -> tuple[str, str, str]:
    """"Acme | Senior QA Engineer | Berlin, Germany | ONSITE" -> (company, title, location)."""
    parts = [one_line(p) for p in re.split(r"\s*\|\s*", header) if one_line(p)]
    if len(parts) < 2:
        return "", header[:110], header[:160]
    company, rest = parts[0], parts[1:]
    title = next((p for p in rest if _ROLE.search(p) and not _PLACE_HINT.match(p)), "")
    rest = [p for p in rest if p != title and not re.search(r"https?://|www\.", p)]
    # parts that plainly say where: "REMOTE (US/EU)", "Berlin, Germany", "Onsite"
    places = [p[:90] for p in rest if _PLACE_HINT.search(p) or (mentions_place(p) and not _NOT_PLACE.search(p))]
    if not places:
        places = [p for p in rest if not _NOT_PLACE.search(p) and not _ROLE.search(p) and len(p) <= 90]
    location = " | ".join(places)
    return company[:80], (title or header)[:110], location[:160]


class HackerNews(Source):
    name = "hackernews"
    label = "Hacker News: Who is hiring"
    home = "https://news.ycombinator.com"
    coverage = "Global"
    delay = 0.3
    note = "Posts written by the hiring team; most include an email."

    def search(self, q: Query, ctx: Context):
        found = ctx.get_json(API, params={"tags": "story,author_whoishiring", "hitsPerPage": 12})
        threads = [h for h in found.get("hits", []) if "who is hiring" in (h.get("title") or "").lower()]
        threads = threads[: 1 if q.days and q.days <= 31 else 2]
        for thread in threads:
            story = thread["objectID"]
            for page in range(0, 5):
                data = ctx.get_json(
                    API,
                    params={
                        "tags": f"comment,story_{story}",
                        "numericFilters": f"parent_id={story}",
                        "hitsPerPage": 1000,
                        "page": page,
                    },
                )
                hits = data.get("hits") or []
                for hit in hits:
                    raw = hit.get("comment_text") or ""
                    if not raw:
                        continue
                    header = html_to_text(re.split(r"<p>", raw, maxsplit=1)[0])
                    header = one_line(header.split("\n")[0])
                    if not header or header.lower().startswith(("location:", "seeking", "looking for work")):
                        continue  # a job seeker who posted in the wrong thread
                    text = html_to_text(raw.replace("<p>", "\n\n<p>"))
                    if not keyword_matches(q.keyword, text):
                        continue
                    company, title, location = _parse_header(header)
                    yield Job(
                        title=title,
                        company=company,
                        location=location,
                        url=f"https://news.ycombinator.com/item?id={hit['objectID']}",
                        posted=hit.get("created_at") or "",
                        remote=bool(re.search(r"remote", header, re.I)) and not _NO_REMOTE.search(header),
                        description=text,
                    )
                if page + 1 >= (data.get("nbPages") or 1):
                    break
