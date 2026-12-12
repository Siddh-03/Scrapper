"""Wellfound (formerly AngelList Talent): startup jobs. Uses its public role pages."""

from __future__ import annotations

import json

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import keyword_matches, slug
from ._ld import apply_posting, find_posting
from .base import Context, Source

BASE = "https://wellfound.com"


class Wellfound(Source):
    name = "wellfound"
    label = "Wellfound"
    home = BASE
    coverage = "Global"
    delay = 0.8
    note = "Works for common role names (software engineer, qa engineer, product manager...)."

    def search(self, q: Query, ctx: Context):
        role = slug(q.keyword)
        path = f"/role/l/{role}/{slug(q.city)}" if q.city else f"/role/{role}"
        seen: set[str] = set()
        by_title = False  # True when Wellfound has no page for this role and we filter titles ourselves
        for page in range(1, 30):
            r = ctx.get(BASE + path, params={"page": page} if page > 1 else None)
            if r.status_code == 404:
                return
            r.raise_for_status()
            tag = BeautifulSoup(r.text, "lxml").find("script", id="__NEXT_DATA__")
            if not tag or not tag.string:
                return
            props = json.loads(tag.string).get("props", {}).get("pageProps", {})
            if page == 1:
                if q.city and not props.get("location"):
                    ctx.log(f"Wellfound does not know the location '{q.city}'")
                    return
                if not props.get("role"):
                    # unknown role name: the site falls back to every job in the city
                    if not q.city:
                        ctx.log(f"no Wellfound page for the role '{q.keyword}'")
                        return
                    by_title, path = True, f"/location/{slug(q.city)}"
                    ctx.log(f"no role page for '{q.keyword}'; reading all jobs in {q.city} and matching titles")
            if by_title and page > 8:
                return
            state = (props.get("apolloState") or {}).get("data") or {}
            company_of: dict[str, str] = {}
            for key, node in state.items():
                if key.startswith("StartupResult:"):
                    for ref in node.get("highlightedJobListings") or []:
                        company_of[ref.get("__ref", "")] = node.get("name", "")
            fresh = 0
            for key, node in state.items():
                if not key.startswith("JobListingSearchResult:") or not node.get("title"):
                    continue
                job_id = str(node.get("id") or "")
                if not job_id or job_id in seen:
                    continue
                seen.add(job_id)
                fresh += 1
                if by_title and not keyword_matches(q.keyword, node["title"]):
                    continue
                places = list(dict.fromkeys(node.get("locationNames") or []))
                location = " / ".join(places)
                open_to = list(dict.fromkeys(node.get("acceptedRemoteLocationNames") or []))
                if node.get("remote") and open_to:
                    location += " (remote in " + ", ".join(open_to) + ")"
                low, high = node.get("yearsExperienceMin"), node.get("yearsExperienceMax")
                experience = f"{low}-{high} years" if low and high else (f"{low}+ years" if low else "")
                yield Job(
                    title=node["title"],
                    company=company_of.get(key, ""),
                    location=location,
                    url=f"{BASE}/jobs/{job_id}-{node.get('slug') or 'job'}",
                    posted=node.get("liveStartAt") or "",
                    salary=node.get("compensation") or "",
                    job_type=str(node.get("jobType") or "").replace("-", " ").capitalize(),
                    experience=experience,
                    remote=bool(node.get("remote")),
                )
            if not fresh:
                return

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        r = ctx.get(job.url)
        if r.status_code == 200:
            apply_posting(job, find_posting(r.text))
