"""Apna: public job feed JSON plus the public job page for the description."""

from __future__ import annotations

import json
import re

from bs4 import BeautifulSoup

from ..location import aliases
from ..models import Job, Query
from ..textutil import html_to_text, slug
from .base import Context, Source

API = "https://production.apna.co/user-profile-orchestrator/public/v1/jobs/"
PAGE_SIZE = 50


class Apna(Source):
    name = "apna"
    label = "Apna"
    home = "https://apna.co"
    coverage = "India"

    def _city_ids(self, city: str, ctx: Context) -> dict:
        """Apna's ids for a city, read from its public "jobs in <city>" page."""
        tried = []
        for name in aliases(city):
            for sep in ("-", "_"):
                s = slug(name).replace("-", sep)
                if s in tried:
                    continue
                tried.append(s)
                r = ctx.get(f"{self.home}/jobs/jobs-in-{s}")
                if r.status_code != 200:
                    continue
                m = re.search(r'initialBEQueryData\\":(\{.*?\})', r.text)
                if not m:
                    continue
                try:
                    data = json.loads(m.group(1).replace('\\"', '"'))
                except ValueError:
                    continue
                if data.get("nb_location_city_id"):
                    return {
                        k: data[k]
                        for k in ("nb_location_city_id", "nb_location_cluster_id")
                        if data.get(k)
                    }
        return {}

    def _job(self, j: dict) -> Job | None:
        url = j.get("public_url") or ""
        if not url or not j.get("title"):
            return None
        tags = [t.get("text", "") for t in (j.get("ui_tags") or [])]
        lo, hi = j.get("min_salary") or 0, j.get("max_salary") or 0
        salary = j.get("salary_detail") or ""
        if lo and hi:
            salary = f"₹{lo:,} - ₹{hi:,} a month"
        if salary.lower() == "not disclosed":
            salary = ""
        posted = j.get("last_updated") or j.get("created_on") or ""
        if posted.startswith("1970"):  # the feed sends milliseconds as seconds for some jobs
            posted = ""
        return Job(
            title=j["title"],
            company=(j.get("organization") or {}).get("name") or "",
            location=j.get("location_name") or "",
            country="India",
            url=url,
            posted=posted[:10],
            salary=salary,
            job_type=next((t for t in tags if t in ("Full Time", "Part Time", "Internship", "Contract")), ""),
            experience=next((t for t in tags if t.startswith(("Min.", "Fresher", "Any exp"))), ""),
            remote=bool(j.get("is_wfh")) or "Work from Home" in tags,
            apply_url=j.get("external_job_url") or "",
        )

    def _feed(self, params: dict, ctx: Context):
        page = 1
        while not ctx.stopped:
            r = ctx.get(API, params={**params, "page": page, "page_size": PAGE_SIZE})
            if r.status_code != 200:  # unknown title slugs answer 500
                return
            jobs = ((r.json().get("results") or {}).get("jobs")) or []
            if not jobs:
                return
            yield from jobs
            if len(jobs) < PAGE_SIZE:
                return
            page += 1

    def search(self, q: Query, ctx: Context):
        seen: set = set()
        feeds = []
        # 1) the site's "<title> jobs in <city>" feed: exact city, narrower titles
        if q.city:
            ids = self._city_ids(q.city, ctx)
            if ids:
                feeds.append({"job_title_slug": slug(q.keyword), **ids})
        # 2) free-text search across India (the feed ignores location with text;
        #    the engine keeps only the asked city)
        feeds.append({"search": "true", "text": q.keyword})
        for params in feeds:
            for j in self._feed(params, ctx):
                if j.get("id") in seen:
                    continue
                seen.add(j.get("id"))
                job = self._job(j)
                if job:
                    yield job

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        r = ctx.get(job.url)
        if r.status_code != 200:
            return
        soup = BeautifulSoup(r.text, "lxml")
        box = soup.find(id="job-description")
        text = html_to_text(str(box)) if box else ""
        text = re.sub(r"^Job Description\s*", "", text)
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(tag.string or "")
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                if len(text) < 100:
                    text = html_to_text(data.get("description") or "")
                if not job.posted:
                    job.posted = (data.get("datePosted") or "")[:10]
                break
        if text:
            job.description = text
