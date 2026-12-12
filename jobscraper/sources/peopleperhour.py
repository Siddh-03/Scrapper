from __future__ import annotations

import json
import re

from ..models import Job, Query
from ..textutil import clean_text
from .base import Context, Source

URL = "https://www.peopleperhour.com/freelance-jobs"
_STATE = re.compile(r"window\.PPHReact\.initialState\s*=\s*(\{.*?\});?\s*(?:window\.|</script>)", re.S)


class PeoplePerHour(Source):
    """PeoplePerHour projects, read from the data embedded in its public search page."""

    name = "peopleperhour"
    label = "PeoplePerHour"
    home = URL
    coverage = "Freelance"
    freelance = True
    delay = 1.0

    def search(self, q: Query, ctx: Context):
        page = 1
        while not ctx.stopped and page <= 25:
            r = ctx.get(URL, params={"keyword": q.keyword, "page": page})
            r.raise_for_status()
            m = _STATE.search(r.text)
            if not m:
                return
            state = json.loads(m.group(1))
            main = (state.get("freelanceJobs") or {}).get("main") or {}
            projects = (state.get("entities") or {}).get("projects") or {}
            rows = main.get("data") or []
            if not rows:
                return
            for ref in rows:
                a = (projects.get(str(ref.get("id"))) or {}).get("attributes") or {}
                if not a.get("title"):
                    continue
                budget, currency = a.get("budget"), a.get("currency") or ""
                hourly = str(a.get("item_type") or a.get("type") or "").lower().startswith("hour")
                money = f"{currency} {budget:,.0f}" + (" per hour" if hourly else " fixed price") if budget else ""
                place = a.get("location") if isinstance(a.get("location"), str) else ""
                yield Job(
                    title=a["title"],
                    company="Client on PeoplePerHour",
                    location=f"Remote (client in {place})" if place else "Remote",
                    url=a.get("url") or URL,
                    description=clean_text(a.get("proj_desc")),
                    posted=a.get("posted_dt") or a.get("date_posted") or "",
                    salary=money,
                    job_type="Freelance, hourly" if hourly else "Freelance, fixed price",
                    remote=True,
                )
            total = int((main.get("meta") or {}).get("total-pages") or 1)
            if page >= total:
                return
            page += 1
