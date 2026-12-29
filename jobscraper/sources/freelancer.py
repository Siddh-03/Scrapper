from __future__ import annotations

import time

from ..models import Job, Query
from ..textutil import clean_text, keyword_matches
from .base import Context, Source

API = "https://www.freelancer.com/api/projects/0.1/projects/active/"
PER_PAGE = 50


class Freelancer(Source):
    """Freelancer.com open projects, from the site's public project search."""

    name = "freelancer"
    label = "Freelancer.com"
    home = "https://www.freelancer.com/jobs"
    coverage = "Freelance"
    freelance = True
    note = "Remote projects you bid on; the budget is the client's range."

    def search(self, q: Query, ctx: Context):
        offset = 0
        while not ctx.stopped:
            params = {
                "query": q.keyword, "limit": PER_PAGE, "offset": offset,
                "full_description": "true", "job_details": "true", "compact": "true",
            }
            if q.days:
                params["from_time"] = int(time.time()) - q.days * 86400
            result = (ctx.get_json(API, params=params) or {}).get("result") or {}
            projects = result.get("projects") or []
            if not projects:
                return
            for p in projects:
                if p.get("deleted") or p.get("nonpublic"):
                    continue
                budget = p.get("budget") or {}
                code = (p.get("currency") or {}).get("code", "")
                lo, hi = budget.get("minimum"), budget.get("maximum")
                money = ""
                if lo or hi:
                    span = f"{lo:,.0f} - {hi:,.0f}" if lo and hi else f"{(lo or hi):,.0f}"
                    money = f"{code} {span}" + (" per hour" if p.get("type") == "hourly" else " fixed price")
                skills = ", ".join(j.get("name", "") for j in p.get("jobs") or [] if j.get("name"))
                text = clean_text(p.get("description") or p.get("preview_description"))
                # the site's search is loose: keep projects that really mention the keyword
                if not keyword_matches(q.keyword, p.get("title"), skills, text):
                    continue
                if skills:
                    text += "\n\nSkills: " + skills
                country = ((p.get("location") or {}).get("country") or {}).get("name", "")
                yield Job(
                    title=p.get("title", ""),
                    company="Client on Freelancer.com",
                    location=country if p.get("local") else (f"Remote (client in {country})" if country else "Remote"),
                    url=f"https://www.freelancer.com/projects/{p.get('seo_url') or p.get('id')}",
                    description=text,
                    posted=p.get("time_submitted") or p.get("submitdate"),
                    salary=money,
                    job_type="Freelance, hourly" if p.get("type") == "hourly" else "Freelance, fixed price",
                    remote=not p.get("local"),
                )
            offset += PER_PAGE
            if offset >= int(result.get("total_count") or 0):
                return
