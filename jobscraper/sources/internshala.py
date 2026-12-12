"""Internshala: jobs and internships, read from the public listing pages."""

from __future__ import annotations

from bs4 import BeautifulSoup

from ..location import aliases
from ..models import Job, Query
from ..textutil import html_to_text, one_line, slug
from ._india_util import loosely_relevant
from .base import Context, Source

MAX_PAGES = 15


class Internshala(Source):
    name = "internshala"
    label = "Internshala"
    home = "https://internshala.com"
    coverage = "India"
    note = "Jobs and internships, mostly entry level"

    def _cards(self, url: str, ctx: Context):
        r = ctx.get(url)
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "lxml")
        return soup.select(".individual_internship[data-href]")

    def _job(self, card, kind: str) -> Job | None:
        link = card.select_one(".job-title-href")
        if not link:
            return None
        loc = card.select_one(".locations")
        location = one_line(loc.get_text(" ", strip=True)).replace(" ,", ",") if loc else ""
        salary = experience = ""
        for item in card.select(".row-1-item"):
            icon = item.find("i")
            cls = " ".join(icon.get("class", [])) if icon else ""
            span = item.select_one("span.desktop") or item.find("span")
            text = one_line(span.get_text(" ", strip=True)) if span else ""
            if "money" in cls:
                salary = text
            elif "briefcase" in cls:
                experience = text
            elif "calendar" in cls and kind == "Internship":
                experience = text  # internship duration
        posted = card.select_one(".status-success span, .status-inactive span, .status-info span")
        about = card.select_one(".about_job .text")
        company = card.select_one(".company-name")
        low = location.lower()
        # internships also show up in the jobs list; the card says which it is
        kind = "Internship" if card.get("employment_type") == "internship" else kind
        return Job(
            title=one_line(link.get_text(" ", strip=True)),
            company=one_line(company.get_text(" ", strip=True)) if company else "",
            location=location,
            country="India",
            url=self.home + card["data-href"],
            posted=one_line(posted.get_text()) if posted else "",
            salary=salary,
            experience=experience,
            job_type=kind,
            remote="work from home" in low or "remote" in low,
            extra={"about": one_line(about.get_text(" ", strip=True)) if about else ""},
        )

    def _list(self, section: str, where: str, kind: str, q: Query, ctx: Context):
        # /jobs/jobs-in-<city>/keywords-<keyword>/page-N/
        keyword = slug(q.keyword)  # the site wants words joined by hyphens
        city_slugs = [slug(a) for a in aliases(q.city)] if q.city else [""]
        for city in dict.fromkeys(city_slugs):
            base = f"{self.home}/{section}/"
            if city:
                base += f"{where}-in-{city}/"
            base += f"keywords-{keyword}/"
            got_any = False
            for page in range(1, MAX_PAGES + 1):
                if ctx.stopped:
                    return
                cards = self._cards(base if page == 1 else f"{base}page-{page}/", ctx)
                if not cards:
                    break
                got_any = True
                for card in cards:
                    job = self._job(card, kind)
                    # Internshala pads keyword searches with loosely related posts
                    if job and loosely_relevant(q.keyword, job.title, job.extra.get("about"), stem=True):
                        yield job
                if len(cards) < 40:
                    break
            if got_any:
                return  # this spelling of the city worked; no need to try the others

    def search(self, q: Query, ctx: Context):
        yield from self._list("jobs", "jobs", "", q, ctx)
        yield from self._list("internships", "internship", "Internship", q, ctx)

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        r = ctx.get(job.url)
        if r.status_code != 200:
            return
        soup = BeautifulSoup(r.text, "lxml")
        box = soup.select_one(".internship_details")
        if not box:
            return
        for junk in box.select("script, style, .apply_now_button, button"):
            junk.decompose()
        job.description = html_to_text(str(box))
