"""Cutshort: startup and tech jobs, read from its public "<skill> jobs in <city>" pages."""

from __future__ import annotations

import json
import re

from bs4 import BeautifulSoup

from ..location import aliases
from ..models import Job, Query
from ..textutil import html_to_text, norm, slug
from ._india_util import loosely_relevant
from .base import Context, Source

# Cutshort's own names for the cities it has pages for.
_CITY_SLUGS = {
    "bangalore": "bangalore-bengaluru",
    "delhi": "delhi-ncr-gurgaon-noida",
    "new delhi": "delhi-ncr-gurgaon-noida",
    "gurgaon": "delhi-ncr-gurgaon-noida",
    "noida": "delhi-ncr-gurgaon-noida",
    "kochi": "kochi-cochin",
}
_ROLE_WORDS = ("developer", "engineer", "programmer", "specialist", "executive", "manager", "jobs", "job")
_SPACED_EMAIL = re.compile(r"([A-Za-z0-9._%+-]+)\s*@\s*([A-Za-z0-9-]+(?:\s*\.\s*[A-Za-z0-9-]+)+)")
_SPACED_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\s-]){9,12}\d(?!\d)")


class Cutshort(Source):
    name = "cutshort"
    label = "Cutshort"
    home = "https://cutshort.io"
    coverage = "India"
    note = "Works for skill keywords (python, react native, devops, sales...); up to 50 newest per search"

    def _page(self, path: str, ctx: Context) -> list[dict]:
        r = ctx.get(f"{self.home}/jobs/{path}")
        if r.status_code != 200:
            return []
        tag = BeautifulSoup(r.text, "lxml").find("script", id="__NEXT_DATA__")
        if not tag or not tag.string:
            return []
        try:
            state = json.loads(tag.string)["props"]["pageProps"].get("dehydratedState") or {}
            for query in state.get("queries", []):
                if query.get("queryKey", [None])[0] == "jobListData":
                    return query["state"]["data"]["data"]["pageData"].get("jobs") or []
        except (KeyError, TypeError, ValueError):
            pass
        return []

    def _keyword_slugs(self, keyword: str) -> list[str]:
        full = slug(keyword)
        out = [full]
        words = full.split("-")
        while len(words) > 1 and words[-1] in _ROLE_WORDS:
            words = words[:-1]
            out.append("-".join(words))
        if full.endswith("-engineer"):
            out.append(full + "ing")  # software-engineer -> software-engineering
        if full.endswith("-developer"):
            out.append(full[: -len("developer")] + "development")
        if not full.endswith(_ROLE_WORDS):
            out.append(full + "-developer")
        return list(dict.fromkeys(out))

    def _city_slugs(self, city: str) -> list[str]:
        if not city:
            return [""]
        out = []
        for name in aliases(city):
            out.append(_CITY_SLUGS.get(name, slug(name)))
        out.append("")  # India-wide page; the engine keeps only the asked city
        return list(dict.fromkeys(out))

    def search(self, q: Query, ctx: Context):
        for city in self._city_slugs(q.city):
            for kw in self._keyword_slugs(q.keyword):
                if ctx.stopped:
                    return
                rows = self._page(f"{kw}-jobs-in-{city}" if city else f"{kw}-jobs", ctx)
                if not rows:
                    continue
                for j in rows:
                    url, title = j.get("publicUrl") or "", j.get("headline") or ""
                    if not url or not title:
                        continue
                    skills = j.get("allSkills") or []
                    if not loosely_relevant(q.keyword, title, " ".join(skills), j.get("sanitizedComment")):
                        continue
                    text = html_to_text(j.get("sanitizedComment") or "")
                    if skills:
                        text += "\n\nSkills: " + ", ".join(skills)
                    # recruiters here often write "name @company. com" and "9 8 7 6 ..."
                    emails = [f"{u}@{re.sub(r'\s+', '', h)}".lower() for u, h in _SPACED_EMAIL.findall(text)]
                    phones = [re.sub(r"[\s-]", "", m) for m in _SPACED_PHONE.findall(text)]
                    exp = j.get("expRange") or {}
                    remote_type = j.get("remoteType") or ""
                    places = j.get("locations") or []
                    yield Job(
                        title=title,
                        company=(j.get("companyDetails") or {}).get("name") or "",
                        location=j.get("locationsText") or ", ".join(places),
                        country="India",
                        url=url,
                        description=text,
                        salary=j.get("salaryRangeText") or "",
                        job_type=", ".join(t.replace("_", " ").title() for t in (j.get("roleTypes") or [])),
                        experience=f"{exp.get('min')}-{exp.get('max')} years" if exp.get("max") else "",
                        remote=remote_type in ("remote_only", "remote_okay") or any("remote" in norm(p) for p in places),
                        emails=emails,
                        phones=phones,
                    )
                return  # one working page is the whole result set (the site has no paging)
        ctx.log("no Cutshort page for this keyword (it has pages for skills like python, react, sales)")
