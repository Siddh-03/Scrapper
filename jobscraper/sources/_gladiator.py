"""Shared code for iimjobs.com and hirist.tech (same company, same public API)."""

from __future__ import annotations

from ..location import aliases
from ..models import Job, Query
from ..textutil import html_to_text, norm
from .base import Context, Source

# City / region ids the sites' own search filter uses (from their public page script).
LOCATION_IDS = {
    'Metros': 87, 'Anywhere in India': 88, 'Overseas/International': 89, 'Abu Dhabi': 100, 'Afghanistan': 109,
    'Africa': 26, 'Agra': 136, 'Ahmedabad': 53, 'Amritsar': 45, 'Andaman and Nicobar Island': 162,
    'Andhra Pradesh': 34, 'Arunachal Pradesh': 127, 'Assam': 123, 'Aurangabad': 79, 'Australia': 165,
    'Baddi': 140, 'Bahrain': 90, 'Bangalore': 3, 'Bangladesh': 107, 'Bhopal': 121, 'Bhubaneshwar': 65,
    'Bhutan': 105, 'Bihar': 19, 'Canada': 167, 'Chandigarh': 14, 'Chennai': 6, 'Chhattisgarh': 64,
    'China': 108, 'Cochin/Kochi': 70, 'Coimbatore': 84, 'Cuttack': 86, 'Dadra and Nagar Haveli': 161,
    'Daman and Diu': 160, 'Dehradun': 58, 'Delhi': 36, 'Delhi NCR': 1, 'Dhaka': 106, 'Doha': 98,
    'Dubai': 91, 'Egypt': 113, 'England': 170, 'Ethiopia': 112, 'EU': 28, 'Faridabad': 40,
    'Gandhinagar': 55, 'Germany': 168, 'Ghaziabad': 41, 'Goa': 13, 'Greater Noida': 39, 'Gujarat': 8,
    'Guntur': 77, 'Gurgaon/Gurugram': 37, 'Guwahati': 12, 'Gwalior': 141, 'Haridwar': 57, 'Haryana': 16,
    'Himachal Pradesh': 153, 'Hong Kong': 30, 'Hosur': 71, 'Hubli': 72, 'Hyderabad': 4, 'Imphal': 137,
    'Indore': 130, 'Indonesia': 103, 'Jaipur': 11, 'Jalandhar': 46, 'Jammu': 43, 'Jammu & Kashmir': 42,
    'Jamnagar': 147, 'Jamshedpur': 63, 'Japan': 166, 'Jharkhand': 20, 'Jodhpur': 52, 'Kabul': 92,
    'Kanpur': 133, 'Karnataka': 31, 'Kenya': 114, 'Kerala': 17, 'Kolkata': 5, 'Kozhikode': 146,
    'Kuwait': 93, 'Lakshadweep': 163, 'London': 95, 'Lucknow': 60, 'Ludhiana': 48, 'Madurai': 83,
    'Maharashtra': 9, 'Malaysia': 27, 'Manesar': 138, 'Mangalore': 134, 'Manipur': 124, 'Meghalaya': 125,
    'Middle East': 25, 'Mizoram': 122, 'Mohali': 131, 'MP': 10, 'Mumbai': 2, 'Muscat': 97, 'Mysore': 73,
    'Nagaland': 128, 'Nagpur': 66, 'Nairobi': 115, 'Nasik': 67, 'Navi Mumbai': 68, 'Nepal': 104,
    'Nigeria': 94, 'Noida': 38, 'Odisha': 18, 'Oman': 96, 'Pakistan': 110, 'Panchkula': 142,
    'Panipat': 50, 'Patiala': 47, 'Patna': 61, 'Philippines': 120, 'Pondicherry': 85, 'Pune': 7,
    'Punjab': 15, 'Qatar': 99, 'Raipur': 74, 'Rajasthan': 33, 'Rajkot': 80, 'Ranchi': 62, 'Remote': 132,
    'Riyadh': 102, 'Salem': 149, 'Saudi Arabia': 101, 'Secunderabad': 144, 'Shillong': 139, 'Shimla': 152,
    'Sikkim': 158, 'Siliguri': 143, 'Silvassa': 135, 'Singapore': 24, 'Sonipat': 49, 'South Africa': 117,
    'Sri Lanka': 111, 'Srinagar': 44, 'Surat': 54, 'Switzerland': 169, 'Tamil Nadu': 32, 'Tanzania': 116,
    'Telangana': 35, 'Thane': 69, 'Tiruchirappalli': 148, 'Tirupati': 150, 'Tripura': 126,
    'Trivandrum/Thiruvananthapuram': 75, 'Udaipur': 51, 'UK': 23, 'UP': 21, 'US': 22, 'Uttarakhand': 59,
    'Vadodara/Baroda': 56, 'Vapi': 145, 'Varanasi/Banaras': 81, 'Vellore': 151, 'Vijayawada': 76,
    'Vishakhapatnam/Vizag': 78, 'Warangal': 82, 'West Bengal': 129, 'Zambia': 119, 'Zimbabwe': 118,
}
_OUTSIDE_INDIA = {
    'Abu Dhabi', 'Afghanistan', 'Africa', 'Australia', 'Bahrain', 'Bangladesh', 'Bhutan', 'Canada', 'China',
    'Dhaka', 'Doha', 'Dubai', 'Egypt', 'England', 'Ethiopia', 'EU', 'Germany', 'Hong Kong', 'Indonesia',
    'Japan', 'Kabul', 'Kenya', 'Kuwait', 'London', 'Malaysia', 'Middle East', 'Muscat', 'Nairobi', 'Nepal',
    'Nigeria', 'Oman', 'Pakistan', 'Philippines', 'Qatar', 'Riyadh', 'Saudi Arabia', 'Singapore',
    'South Africa', 'Sri Lanka', 'Switzerland', 'Tanzania', 'UK', 'US', 'Zambia', 'Zimbabwe',
    'Overseas/International',
}


def location_ids(city: str) -> list[int]:
    """The site's ids for a city, e.g. "Delhi" -> Delhi and Delhi NCR."""
    wanted = set(aliases(city))
    ids = []
    for name, loc_id in LOCATION_IDS.items():
        parts = {norm(p) for p in name.split("/")} | {norm(name)}
        if wanted & parts:
            ids.append(loc_id)
    if "delhi" in wanted or "new delhi" in wanted:
        ids.append(LOCATION_IDS["Delhi NCR"])
    return list(dict.fromkeys(ids))


class GladiatorSource(Source):
    """Base for the two sites; subclasses set name/label/home/api."""

    coverage = "India"
    api = ""  # e.g. https://gladiator.hirist.com
    _headers = {"Accept": "application/json", "version": "2"}

    def search(self, q: Query, ctx: Context):
        params = {"query": q.keyword, "posting": 0, "industry": "", "size": 20}
        ids = location_ids(q.city) if q.city else []
        if ids:
            params["loc"] = ",".join(map(str, ids))
        page = 0
        while not ctx.stopped:
            data = ctx.get_json(f"{self.api}/job/search", params={**params, "page": page}, headers=self._headers)
            rows = data.get("data") or []
            if not rows:
                return
            for j in rows:
                url = j.get("jobDetailUrl") or ""
                title = (j.get("title") or "").strip()
                if not url or not title:
                    continue
                company = ((j.get("companyData") or {}).get("companyName") or "").strip()
                if company and title.lower().startswith(company.lower() + " - "):
                    title = title[len(company) + 3:]
                places = [p.get("name", "") for p in (j.get("locations") or j.get("location") or [])]
                if j.get("otherLocation"):
                    places.append(str(j["otherLocation"]))
                abroad = bool(places) and all(p in _OUTSIDE_INDIA for p in places)
                lo, hi = j.get("minSal") or 0, j.get("maxSal") or 0
                salary = f"₹{lo}-{hi} LPA" if hi and not j.get("hideSal") else ""
                yield Job(
                    title=title,
                    company=company,
                    location=", ".join(p for p in places if p),
                    country="" if abroad else "India",
                    url=url,
                    posted=j.get("createdTimeMs") or j.get("createdTime") or "",
                    salary=salary,
                    experience=f"{j.get('min')}-{j.get('max')} years" if j.get("max") else "",
                    remote=bool(j.get("workFromHome")) or "Remote" in places,
                    apply_url=j.get("applyUrl") or "",
                    extra={"id": j.get("id")},
                )
            if not data.get("hasMore"):
                return
            page += 1

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        job_id = job.extra.get("id")
        if not job_id:
            return
        r = ctx.get(f"{self.api}/job/detail", params={"jobcode": job_id}, headers=self._headers)
        if r.status_code != 200:
            return
        d = r.json().get("data") or {}
        job.description = html_to_text(d.get("introText") or "")
