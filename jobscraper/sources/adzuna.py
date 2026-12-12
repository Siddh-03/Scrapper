"""Adzuna: a job search engine with one site per country.

Uses the public search pages. If ADZUNA_APP_ID and ADZUNA_APP_KEY are set
(free at https://developer.adzuna.com) the official API is used instead, which
works for every Adzuna country even where the website asks for a captcha.
"""

from __future__ import annotations

import os
import re

from ..models import Job, Query
from ..textutil import html_to_text, one_line
from ._countries import country_code, country_name
from ._ld import apply_posting, find_posting
from .base import Blocked, Context, Source

DOMAINS = {
    "in": "www.adzuna.in", "gb": "www.adzuna.co.uk", "us": "www.adzuna.com", "au": "www.adzuna.com.au",
    "ca": "www.adzuna.ca", "de": "www.adzuna.de", "fr": "www.adzuna.fr", "nl": "www.adzuna.nl",
    "sg": "www.adzuna.sg", "nz": "www.adzuna.co.nz", "za": "www.adzuna.co.za", "br": "www.adzuna.com.br",
    "pl": "www.adzuna.pl", "it": "www.adzuna.it", "es": "www.adzuna.es", "at": "www.adzuna.at",
    "be": "www.adzuna.be", "ch": "www.adzuna.ch", "mx": "www.adzuna.com.mx",
}
_FRESH = (1, 3, 7, 14, 30)  # values the site's "posted in the last N days" filter takes


def _place(text: str) -> str:
    """"BANGALORE" -> "Bangalore"; "Pune, Maharashtra &Plus; 1 Location" -> "Pune, Maharashtra"."""
    text = re.sub(r"(?i)\s*(?:&plus;|\+)\s*\d+\s+locations?.*$", "", one_line(text))
    return text.title() if text.isupper() else text


class Adzuna(Source):
    name = "adzuna"
    label = "Adzuna"
    home = "https://www.adzuna.com"
    coverage = "Global"
    delay = 0.6
    note = "India and Australia work without a key; other countries need the free Adzuna API key."

    def search(self, q: Query, ctx: Context):
        code = country_code(q)
        if code not in DOMAINS:
            ctx.log(f"Adzuna has no site for {country_name(code)}; skipping")
            return
        app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
        if app_id and app_key:
            yield from self._api(q, ctx, code, app_id, app_key)
        else:
            yield from self._html(q, ctx, code)

    # -- public website ----------------------------------------------------
    def _html(self, q: Query, ctx: Context, code: str):
        domain = DOMAINS[code]
        seen: set[str] = set()
        for page in range(1, 40):
            params = {"q": q.keyword, "p": page}
            if q.city:
                params["w"] = q.city
            if q.days:
                params["f"] = next((d for d in _FRESH if d >= q.days), 30)
            r = ctx.get(f"https://{domain}/search", params=params)
            if r.status_code == 405 or "Human Verification" in r.text[:3000]:
                raise Blocked(
                    f"{domain} asks for a captcha; set ADZUNA_APP_ID and ADZUNA_APP_KEY to use the official API"
                )
            r.raise_for_status()
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(r.text, "lxml")
            cards = soup.select("article[data-aid]")
            fresh = 0
            for card in cards:
                aid = card.get("data-aid", "")
                link = card.select_one("h2 a") or card.select_one("a[data-js=jobLink]")
                if not aid or not link or aid in seen:
                    continue
                seen.add(aid)
                fresh += 1
                company = card.select_one(".ui-company")
                place = card.select_one(".ui-location")
                salary = card.select_one(".ui-salary")
                snippet = card.select_one(".max-snippet-height")
                yield Job(
                    title=link.get_text(" ", strip=True),
                    company=company.get_text(" ", strip=True) if company else "",
                    location=_place(place.get_text(" ", strip=True)) if place else "",
                    country=country_name(code),
                    url=f"https://{domain}/details/{aid}",
                    salary=one_line(salary.find(string=True, recursive=False)) if salary else "",
                    description="" if q.details else (one_line(snippet.get_text(" ")) if snippet else ""),
                    extra={"snippet": one_line(snippet.get_text(" ")) if snippet else "", "domain": domain, "aid": aid},
                )
            if not fresh:
                return

    # -- official API --------------------------------------------------------
    def _api(self, q: Query, ctx: Context, code: str, app_id: str, app_key: str):
        domain = DOMAINS[code]
        for page in range(1, 40):
            params = {
                "app_id": app_id, "app_key": app_key, "what": q.keyword,
                "results_per_page": 50, "content-type": "application/json",
            }
            if q.city:
                params["where"] = q.city
            if q.days:
                params["max_days_old"] = q.days
                params["sort_by"] = "date"
            data = ctx.get_json(f"https://api.adzuna.com/v1/api/jobs/{code}/search/{page}", params=params)
            results = data.get("results") or []
            for item in results:
                snippet = html_to_text(item.get("description"))
                low, high = item.get("salary_min"), item.get("salary_max")
                salary = ""
                if low and high and str(item.get("salary_is_predicted")) != "1":
                    salary = f"{low:,.0f} - {high:,.0f}" if low != high else f"{low:,.0f}"
                kind = " ".join(x for x in (item.get("contract_time"), item.get("contract_type")) if x)
                yield Job(
                    title=html_to_text(item.get("title")),
                    company=(item.get("company") or {}).get("display_name", ""),
                    location=(item.get("location") or {}).get("display_name", ""),
                    country=country_name(code),
                    url=f"https://{domain}/details/{item.get('id')}" if item.get("id") else item.get("redirect_url", ""),
                    apply_url=item.get("redirect_url", ""),
                    posted=item.get("created", ""),
                    salary=salary,
                    job_type=kind.replace("_", " ").capitalize(),
                    description="" if q.details else snippet,
                    extra={"snippet": snippet, "domain": domain, "aid": str(item.get("id") or "")},
                )
            if len(results) < 50:
                return

    # -- full description ----------------------------------------------------
    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        snippet = job.extra.get("snippet", "")
        aid, domain = job.extra.get("aid"), job.extra.get("domain")
        if not aid or getattr(ctx, "_adzuna_details_blocked", False):
            job.description = snippet
            return
        try:
            r = ctx.get(f"https://{domain}/details/{aid}")
            if r.status_code != 200 or "Human Verification" in r.text[:3000]:
                raise Blocked("captcha")
            posting = find_posting(r.text)
            apply_posting(job, posting)
            org = (posting or {}).get("hiringOrganization")
            if job.company.isupper() and isinstance(org, dict) and org.get("name"):
                job.company = one_line(org["name"])  # listing cards print it in capitals
        except Blocked:
            ctx._adzuna_details_blocked = True
            ctx.log("job pages ask for a captcha; keeping the short description from the listing")
        finally:
            if len(job.description) < len(snippet):
                job.description = snippet
