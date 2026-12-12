"""TimesJobs: the public JSON API its own search page calls."""

from __future__ import annotations

from urllib.parse import quote

from ..models import Job, Query
from ..textutil import html_to_text
from ._india_util import inr, loosely_relevant
from .base import Context, Source

LIST = "https://tjapi.timesjobs.com/search/api/v1/search/jobs/list"
DETAIL = "https://tjapi.timesjobs.com/job-api/api/jobs/public/"
HEADERS = {"Accept": "application/json, text/plain, */*", "Referer": "https://www.timesjobs.com/"}
SIZE = 25


class TimesJobs(Source):
    name = "timesjobs"
    label = "TimesJobs"
    home = "https://www.timesjobs.com"
    coverage = "India"

    def search(self, q: Query, ctx: Context):
        page = 1
        while not ctx.stopped:
            body = {
                "keyword": q.keyword, "location": q.city, "experience": "",
                "page": str(page), "size": str(SIZE), "jobFunctions": [],
                "company": "", "industry": "", "functionAreaId": "", "jobFunction": "",
            }
            r = ctx.post(LIST, json=body, headers=HEADERS)
            r.raise_for_status()
            data = r.json()
            rows = data.get("jobs") or []
            if not rows:
                return
            for j in rows:
                url = j.get("jobDetailUrl") or ""
                title = j.get("title") or ""
                if not url or not title:
                    continue
                # the site's search also matches loosely on the description
                if not loosely_relevant(q.keyword, title, j.get("skills"), j.get("description")):
                    continue
                lo, hi = j.get("lowSalary") or -1, j.get("highSalary") or -1
                salary = f"{inr(lo)} - {inr(hi)} a year" if lo > 0 and hi > 0 else ""
                a, b = j.get("experienceFrom"), j.get("experienceTo")
                yield Job(
                    title=title,
                    company=j.get("company") or j.get("hfCompany") or "",
                    location=j.get("location") or "",
                    country="India",
                    url=url,
                    posted=j.get("postDate") or "",
                    salary=salary,
                    experience=f"{a}-{b} years" if a is not None and b is not None else "",
                    remote=(j.get("jobType") or "").upper() in ("WFH", "REMOTE"),
                    extra={"key": url.split("-jobid-")[-1] if "-jobid-" in url else ""},
                )
            if page >= int(float(data.get("totalPages") or 0)):
                return
            page += 1

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        key = job.extra.get("key")
        if not key:
            return
        r = ctx.get(DETAIL + quote(key, safe=""), headers=HEADERS)
        if r.status_code != 200:
            return
        d = r.json()
        parts = [html_to_text(d.get("description"))]
        if d.get("desiredCandidate"):
            parts.append("Desired candidate:\n" + html_to_text(d["desiredCandidate"]))
        if d.get("skills"):
            parts.append("Skills: " + str(d["skills"]))
        if d.get("showContact") and d.get("contactInfo"):
            parts.append("Contact: " + html_to_text(d["contactInfo"]))
        if d.get("showAddress") and d.get("address"):
            parts.append("Address: " + html_to_text(d["address"]))
        job.description = "\n\n".join(p for p in parts if p)
        job.job_type = d.get("employmentType") or job.job_type
        if d.get("externalJobsLink"):
            job.apply_url = d["externalJobsLink"]
