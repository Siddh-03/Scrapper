from __future__ import annotations

from ..models import Job, Query
from ..textutil import html_to_text, keyword_matches
from .base import Context, Source

API = "https://api.truelancer.com/api/v1/projects"


class Truelancer(Source):
    """Truelancer projects, from the search its own website calls."""

    name = "truelancer"
    label = "Truelancer"
    home = "https://www.truelancer.com/freelance-jobs"
    coverage = "Freelance"
    freelance = True
    note = "Popular with Indian clients and freelancers."

    def search(self, q: Query, ctx: Context):
        page = 1
        while not ctx.stopped and page <= 30:
            data = (ctx.get_json(API, params={"q": q.keyword, "page": page}) or {}).get("projects") or {}
            rows = data.get("data") or []
            if not rows:
                return
            for row in rows:
                skills = ", ".join(
                    (s.get("name") if isinstance(s, dict) else str(s)) or "" for s in row.get("skills") or []
                )
                # Promoted in-house listings are shown on every search; keep only relevant ones.
                if row.get("isEnterpriseJob") and not keyword_matches(q.keyword, row.get("title"), skills):
                    continue
                kind = row.get("jobTypeName") or ""
                budget, currency = row.get("budget"), row.get("currency") or ""
                money = f"{currency} {budget:,.0f}".strip() if isinstance(budget, (int, float)) and budget else ""
                if money:
                    money += " per hour" if kind.lower() == "hourly" else " fixed price"
                place = ", ".join(x for x in (row.get("city"), (row.get("countryObj") or {}).get("name")) if x)
                yield Job(
                    title=row.get("title", ""),
                    company="Client on Truelancer",
                    location=f"Remote (client in {place})" if place else "Remote",
                    url=(row.get("link") or "").split("?utm_")[0],
                    posted=row.get("created_at", ""),
                    salary=money,
                    job_type=f"Freelance, {kind.lower()}" if kind else "Freelance",
                    remote=True,
                    extra={"id": row.get("id"), "teaser": row.get("description", ""), "skills": skills,
                           "own": row.get("platform") == "marketplace"},
                )
            if not data.get("next_page_url"):
                return
            page += 1

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        text = ""
        if job.extra.get("own"):
            detail = (ctx.get_json(f"{API}/{job.extra['id']}") or {}).get("job") or {}
            text = html_to_text(detail.get("description"))
        text = text or html_to_text(job.extra.get("teaser"))
        if job.extra.get("skills"):
            text += "\n\nSkills: " + job.extra["skills"]
        job.description = text
