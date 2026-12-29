"""Public employer boards. Board IDs come from the server operator, never from search text."""
import html
import os
import re

import requests

from ..keywords import keyword_matches
from ..models import Job
from ..textutil import html_to_text
from ._countries import name_from_any
from .base import Source


class _Boards(Source):
    coverage = "Employer boards"
    local_search = True
    boards = {}

    def search(self, q, ctx):
        key = self.name.upper() + "_BOARDS"
        ids = os.environ.get(key, ",".join(self.boards)).split(",")
        errors = []
        secondary = []
        for token in dict.fromkeys(x.strip() for x in ids if x.strip()):
            if ctx.stopped:
                return
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", token):
                raise ValueError(f"Invalid board ID in {key}")
            name, website = self.boards.get(token, (token, ""))
            try:
                for job in self.read(token, name, q, ctx):
                    if ctx.stopped:
                        return
                    job.company_url = website
                    if not self.local_search or keyword_matches(q.keyword, job.title):
                        yield job
                    elif keyword_matches(q.keyword, job.title, job.description, job.job_type, job.work_mode, job.location):
                        secondary.append(job)
            except (requests.RequestException, KeyError, ValueError) as exc:
                errors.append(f"{token}: {exc}")
                ctx.log(errors[-1])
        yield from secondary
        if errors:
            raise RuntimeError("Board errors (other results kept): " + " / ".join(errors)[:240])


class Greenhouse(_Boards):
    name, label, home = "greenhouse", "Greenhouse", "https://job-boards.greenhouse.io"
    boards = {"razorpaysoftwareprivatelimited": ("Razorpay", "https://razorpay.com"),
              "stripe": ("Stripe", "https://stripe.com")}
    note = "Razorpay and Stripe by default. Set GREENHOUSE_BOARDS to choose employers."

    def read(self, token, name, q, ctx):
        data = ctx.get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true")
        for row in data["jobs"]:
            metadata = {field["name"].lower(): field.get("value") for field in row.get("metadata") or []}
            yield Job(title=row["title"], company=row.get("company_name") or name,
                      location=(row.get("location") or {}).get("name") or "",
                      url=row["absolute_url"], posted=row.get("first_published") or "",
                      job_type=str(metadata.get("employment type") or metadata.get("job type") or ""),
                      work_mode=str(metadata.get("workplace type") or ""),
                      description=html_to_text(html.unescape(row.get("content") or "")))


class Lever(_Boards):
    name, label, home = "lever", "Lever", "https://jobs.lever.co"
    boards = {"zoox": ("Zoox", "https://zoox.com")}
    note = "Zoox by default. Set LEVER_BOARDS to choose employers."

    def read(self, token, name, q, ctx):
        for row in ctx.get_json(f"https://api.lever.co/v0/postings/{token}?mode=json"):
            fields = row.get("categories") or {}
            sections = [row.get("descriptionPlain") or html_to_text(row.get("description"))]
            sections.extend(html_to_text(item.get("content")) for item in row.get("lists") or [])
            sections.append(row.get("additionalPlain") or "")
            yield Job(title=row["text"], company=name, location=fields.get("location") or "",
                      country=name_from_any(row.get("country")), job_type=fields.get("commitment") or "",
                      work_mode=row.get("workplaceType") or "", posted=row.get("createdAt") or "",
                      url=row["hostedUrl"], apply_url=row.get("applyUrl") or "",
                      description="\n".join(sections).strip())


class Ashby(_Boards):
    name, label, home = "ashby", "Ashby", "https://jobs.ashbyhq.com"
    boards = {"notion": ("Notion", "https://www.notion.com"), "ramp": ("Ramp", "https://ramp.com")}
    note = "Notion and Ramp by default. Set ASHBY_BOARDS to choose employers."

    def read(self, token, name, q, ctx):
        data = ctx.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}")
        for row in data["jobs"]:
            if row.get("isListed") is False:
                continue
            places = [row.get("location")] + [x.get("location") for x in row.get("secondaryLocations") or []]
            address = (row.get("address") or {}).get("postalAddress") or {}
            yield Job(title=row["title"], company=name, location=" / ".join(filter(None, places)),
                      country=name_from_any(address.get("addressCountry")),
                      remote=bool(row.get("isRemote")), work_mode=row.get("workplaceType") or "",
                      job_type=row.get("employmentType") or "", posted=row.get("publishedAt") or "",
                      description=row.get("descriptionPlain") or html_to_text(row.get("descriptionHtml")),
                      url=row["jobUrl"], apply_url=row.get("applyUrl") or "")


class SmartRecruiters(_Boards):
    name, label, home = "smartrecruiters", "SmartRecruiters", "https://jobs.smartrecruiters.com"
    boards = {"BoschGroup": ("Bosch Group", "https://www.bosch.com"),
              "AccorHotel": ("Accor", "https://group.accor.com")}
    note = "Bosch and Accor by default. Set SMARTRECRUITERS_BOARDS to choose employers."
    local_search = False

    def read(self, token, name, q, ctx):
        api = f"https://api.smartrecruiters.com/v1/companies/{token}/postings"
        for offset in range(0, 300, 100):
            data = ctx.get_json(api, params={"q": q.keyword, "limit": 100, "offset": offset})
            for row in data["content"]:
                if row.get("visibility", "PUBLIC") != "PUBLIC" or not str(row["id"]).isdigit():
                    continue
                place = row.get("location") or {}
                mode = "hybrid" if place.get("hybrid") else "remote" if place.get("remote") else ""
                yield Job(title=row["name"], company=(row.get("company") or {}).get("name") or name,
                          location=place.get("fullLocation") or place.get("city") or "",
                          country=name_from_any(place.get("country")), work_mode=mode,
                          posted=row.get("releasedDate") or "",
                          job_type=(row.get("typeOfEmployment") or {}).get("label") or "",
                          url=f"{self.home}/{token}/{row['id']}", extra={"api": f"{api}/{row['id']}"})
            if not data["content"] or offset + 100 >= data["totalFound"]:
                break

    def enrich(self, job, q, ctx):
        row = ctx.get_json(job.extra["api"])
        job.url = row.get("postingUrl") or job.url
        job.apply_url = row.get("applyUrl") or ""
        blocks = row.get("jobAd", {}).get("sections") or {}
        job.description = "\n".join(html_to_text(x.get("text")) for x in blocks.values() if isinstance(x, dict))


class Workable(_Boards):
    name, label, home = "workable", "Workable", "https://apply.workable.com"
    boards = {"epignosis": ("Epignosis", "https://www.epignosishq.com")}
    note = "Epignosis by default. Set WORKABLE_BOARDS to choose employers."

    def read(self, token, name, q, ctx):
        data = ctx.get_json(f"https://www.workable.com/api/accounts/{token}?details=true")
        for row in data["jobs"]:
            places = [p.get("city") for p in row.get("locations") or [] if not p.get("hidden")]
            yield Job(title=row["title"], company=data.get("name") or name,
                      url=row["url"], apply_url=row.get("application_url") or "",
                      location=" / ".join(filter(None, places)) or row.get("city") or "",
                      country=row.get("country") or "", remote=row.get("telecommuting") is True,
                      posted=row.get("published_on") or "", experience=row.get("experience") or "",
                      job_type=row.get("employment_type") or "",
                      description=html_to_text(row.get("description")))
