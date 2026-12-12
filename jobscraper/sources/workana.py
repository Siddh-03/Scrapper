from __future__ import annotations

import html
import json
import re

from bs4 import BeautifulSoup

from ..models import Job, Query
from ..textutil import html_to_text, one_line
from .base import Context, Source

BASE = "https://www.workana.com"
_DATA = re.compile(r":results-initials='([^']+)'")


class Workana(Source):
    """Workana projects, read from the data embedded in its public search page."""

    name = "workana"
    label = "Workana"
    home = BASE + "/en/jobs"
    coverage = "Freelance"
    freelance = True
    delay = 1.0

    def search(self, q: Query, ctx: Context):
        page = 1
        while not ctx.stopped and page <= 25:
            r = ctx.get(f"{BASE}/en/jobs", params={"query": q.keyword, "language": "en", "page": page})
            r.raise_for_status()
            m = _DATA.search(r.text)
            if not m:
                return
            data = json.loads(html.unescape(m.group(1)))
            rows = data.get("results") or []
            if not rows:
                return
            for row in rows:
                link = BeautifulSoup(row.get("title") or "", "html.parser").find("a")
                if not link:
                    continue
                flag = BeautifulSoup(row.get("country") or "", "html.parser")
                country = one_line(flag.get_text()) or (flag.find("img") or {}).get("title", "")
                skills = ", ".join(s.get("anchorText", "") for s in row.get("skills") or [])
                text = html_to_text(row.get("description"))
                if skills:
                    text += "\n\nSkills: " + skills
                budget = one_line(row.get("budget"))
                posted = one_line(row.get("postedDate"))
                yield Job(
                    title=one_line(link.get_text()),
                    company="Client on Workana",
                    location=f"Remote (client in {country})" if country else "Remote",
                    url=BASE + link.get("href", ""),
                    description=text,
                    posted="last month" if posted.lower() == "last month" else posted,
                    salary=(budget if "hour" in budget.lower() else budget + " fixed price") if budget else "",
                    job_type="Freelance, hourly" if row.get("isHourly") else "Freelance, fixed price",
                    remote=True,
                )
            pages = int((data.get("pagination") or {}).get("pages") or 1)
            if page >= pages:
                return
            page += 1
