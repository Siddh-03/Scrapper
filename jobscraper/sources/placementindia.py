"""PlacementIndia: public search pages; recruiters often put contacts in the post."""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..location import aliases
from ..models import Job, Query
from ..textutil import html_to_text, one_line, slug
from .base import Context, Source

MAX_PAGES = 12


class PlacementIndia(Source):
    name = "placementindia"
    label = "PlacementIndia"
    home = "https://www.placementindia.com"
    coverage = "India"

    def _job(self, card) -> Job | None:
        link = card.select_one("a.job-name[href]")
        if not link:
            return None
        company = card.select_one(".job-cname")
        experience = salary = location = ""
        for li in card.select(".sjci-need li"):
            icon = (li.find("img") or {}).get("src", "")
            text = one_line(li.get_text(" ", strip=True))
            if "icon_exp" in icon:
                experience = text
            elif "rupee" in icon:
                salary = text
            elif "location" in icon:
                location = text
        summary = card.select_one(".jobInner")
        skills = [one_line(s.get_text()) for s in card.select(".sk_list span")]
        description = html_to_text(str(summary)) if summary else ""
        if skills:
            description += "\n\nSkills: " + ", ".join(s for s in skills if s)
        return Job(
            title=one_line(link.get_text(" ", strip=True)),
            company=one_line(company.get_text(" ", strip=True)) if company else "",
            location=location,
            country="India",
            url=link["href"],
            description=description,
            salary=salary,
            experience=experience,
        )

    def _first_page(self, q: Query, ctx: Context):
        kw = slug(q.keyword)
        cities = [slug(a) for a in aliases(q.city)] if q.city else [""]
        for city in dict.fromkeys(cities):
            path = f"{kw}-jobs-in-{city}.htm" if city else f"{kw}-jobs.htm"
            r = ctx.get(f"{self.home}/job-search/{path}")
            if r.status_code == 200 and "sjci" in r.text:
                return r.text
        return None

    def search(self, q: Query, ctx: Context):
        html = self._first_page(q, ctx)
        if not html:
            return
        seen: set[str] = set()

        def jobs_in(markup: str):
            for card in BeautifulSoup(markup, "lxml").select(".sjci"):
                job = self._job(card)
                if job and job.url not in seen:
                    seen.add(job.url)
                    yield job

        yield from jobs_in(html)
        # "View more jobs": the page posts its own form values back with a page number
        m = re.search(r"\$\.post\('([^']+common_htm_script2\.php)',\s*\{(.*?)\}\s*,\s*function", html, re.S)
        if not m:
            return
        endpoint, literal = m.groups()
        form = {k: v for k, v in re.findall(r"'(\w+)'\s*:\s*'([^']*)'", literal)}
        total = re.search(r"total_pages\s*=\s*(\d+)", html)
        start = re.search(r"track_click\s*=\s*(\d+)", html)
        last = min(int(total.group(1)) if total else 1, MAX_PAGES)
        page = int(start.group(1)) if start else 1
        while page < last and not ctx.stopped:
            r = ctx.post(endpoint, data={**form, "pageno": page},
                         headers={"X-Requested-With": "XMLHttpRequest", "Referer": self.home + "/"})
            if r.status_code != 200 or "sjci" not in r.text:
                return
            before = len(seen)
            yield from jobs_in(r.text)
            if len(seen) == before:
                return
            page += 1

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        from ._ld import apply_posting, find_posting
        r = ctx.get(job.url)
        if r.status_code != 200:
            return
        page = BeautifulSoup(r.content, "lxml", from_encoding="utf-8")
        apply_posting(job, find_posting(page))
        fields = {}
        for label in page.select(".jdl-body li .lbl"):
            value = label.find_next_sibling(class_="val")
            if value:
                fields[label.get_text(strip=True).lower()] = value.get_text(" ", strip=True)
        job.job_type = fields.get("type of job") or job.job_type
        job.work_mode = fields.get("work location type") or job.work_mode
        job.country = fields.get("job country") or job.country
        description = page.select_one(".jdl-body .dyn_text_sec")
        if description:
            job.description = html_to_text(str(description)) or job.description
        m = re.search(r'"datePosted"\s*:\s*"(\d{4}-\d{2}-\d{2})', r.text)
        if m and not job.posted:
            job.posted = m.group(1)
