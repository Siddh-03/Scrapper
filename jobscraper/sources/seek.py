"""SEEK: the main job board of Australia and New Zealand (public search endpoint)."""

from __future__ import annotations

from ..models import Job, Query
from ..textutil import html_to_text
from ._countries import country_name, detect_country
from .base import Context, Source

# country -> (site key, site address)
MARKETS = {
    "au": ("AU-Main", "https://www.seek.com.au"),
    "nz": ("NZ-Main", "https://www.seek.co.nz"),
}
PAGE_SIZE = 30
_DETAILS = 'query { jobDetails(id: "%s") { job { content(platform: WEB) } } }'


class Seek(Source):
    name = "seek"
    label = "SEEK"
    home = "https://www.seek.com.au"
    coverage = "Australia / NZ"
    delay = 0.5
    note = "Runs only for Australian and New Zealand locations."

    def search(self, q: Query, ctx: Context):
        code = detect_country(q) if q.city else "au"
        if code not in MARKETS:
            ctx.log("only covers Australia and New Zealand; skipping (add the country, e.g. 'Geelong, Australia')")
            return
        site_key, base = MARKETS[code]
        api = ("https://au.seek.com" if code == "au" else "https://nz.seek.com") + "/api/jobsearch/v5/search"
        for page in range(1, 30):
            params = {
                "siteKey": site_key, "keywords": q.keyword, "page": page, "pageSize": PAGE_SIZE,
                "locale": f"en-{code.upper()}", "sourcesystem": "houston",
            }
            if q.city:
                params["where"] = q.city
            if q.days:
                params["daterange"] = q.days
            data = ctx.get_json(api, params=params, headers={"Accept": "application/json"})
            rows = data.get("data") or []
            for row in rows:
                job_id = str(row.get("id") or "")
                if not job_id or not row.get("title"):
                    continue
                places = [loc.get("label", "") for loc in row.get("locations") or [] if loc.get("label")]
                modes = [
                    (m.get("label") or {}).get("text", "")
                    for m in (row.get("workArrangements") or {}).get("data") or []
                ]
                teaser = "\n".join(
                    [row.get("teaser") or "", *("- " + b for b in row.get("bulletPoints") or [])]
                ).strip()
                yield Job(
                    title=row["title"],
                    company=row.get("companyName") or (row.get("advertiser") or {}).get("description", ""),
                    location=" / ".join(dict.fromkeys(places)),
                    country=country_name(code),
                    url=f"{base}/job/{job_id}",
                    posted=row.get("listingDate", ""),
                    salary=row.get("salaryLabel") or "",
                    job_type=", ".join(row.get("workTypes") or []),
                    remote=any(m.lower() == "remote" for m in modes),
                    description="" if q.details else teaser,
                    extra={"id": job_id, "teaser": teaser, "graphql": api.split("/api/")[0] + "/graphql"},
                )
            if len(rows) < PAGE_SIZE:
                return

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        teaser = job.extra.get("teaser", "")
        try:
            r = ctx.post(
                job.extra["graphql"],
                json={"query": _DETAILS % job.extra["id"]},
                headers={"Accept": "application/json", "Content-Type": "application/json"},
            )
            content = ((((r.json().get("data") or {}).get("jobDetails") or {}).get("job")) or {}).get("content")
            job.description = html_to_text(content)
        finally:
            if len(job.description) < len(teaser):
                job.description = teaser
