"""Strict location matching: keep a job only when its location is the one asked for."""

from __future__ import annotations

import re

from .models import Job, Query
from .textutil import norm

# Different names for the same place. Matching is on whole words, so
# "bengaluru" also covers "Bengaluru South" and "Bengaluru, Karnataka".
_ALIAS_GROUPS = [
    ["bangalore", "bengaluru", "banglore"],
    ["mumbai", "bombay"],
    ["delhi", "new delhi"],
    ["gurgaon", "gurugram"],
    ["chennai", "madras"],
    ["kolkata", "calcutta"],
    ["pune", "poona"],
    ["kochi", "cochin", "ernakulam"],
    ["thiruvananthapuram", "trivandrum"],
    ["mysore", "mysuru"],
    ["vadodara", "baroda"],
    ["mangalore", "mangaluru"],
    ["visakhapatnam", "vizag", "vishakhapatnam"],
    ["prayagraj", "allahabad"],
    ["belgaum", "belagavi"],
    ["hubli", "hubballi"],
    ["ahmedabad", "ahmadabad", "amdavad"],
    ["hyderabad", "secunderabad"],
    ["pondicherry", "puducherry"],
    ["shimla", "simla"],
    ["varanasi", "banaras", "benares"],
    ["tiruchirappalli", "trichy"],
    ["new york", "nyc", "new york city", "manhattan"],
    ["san francisco", "sf bay area", "bay area"],
    ["los angeles", "greater los angeles"],
    ["washington dc", "washington d c", "district of columbia"],
    ["usa", "us", "united states", "united states of america", "u s", "u s a", "america"],
    ["uk", "united kingdom", "great britain", "u k"],
    ["uae", "united arab emirates", "u a e"],
    ["india", "bharat"],
    ["germany", "deutschland"],
    ["singapore"],
    ["australia"],
    ["munich", "munchen", "muenchen"],
    ["cologne", "koln", "koeln"],
    ["bangkok", "krung thep"],
    ["ho chi minh city", "ho chi minh", "saigon"],
]

# Region names remote boards use, and the countries each one covers.
_ASIA = {"in", "sg", "my", "ph", "id", "hk", "jp", "pk", "bd", "lk", "np"}
_EUROPE = {"gb", "de", "fr", "nl", "ie", "es", "it", "pl", "at", "be", "ch", "se"}
_GULF = {"ae", "sa", "qa"}
_REGIONS = {
    "asia": _ASIA, "apac": _ASIA | {"au", "nz"}, "asia pacific": _ASIA | {"au", "nz"},
    "south asia": {"in", "pk", "bd", "lk", "np"}, "southeast asia": {"sg", "my", "ph", "id"},
    "oceania": {"au", "nz"}, "anz": {"au", "nz"},
    "europe": _EUROPE, "eu": _EUROPE - {"gb", "ch"}, "european union": _EUROPE - {"gb", "ch"},
    "emea": _EUROPE | _GULF | {"za"}, "middle east": _GULF, "mena": _GULF, "gcc": _GULF, "africa": {"za"},
    "americas": {"us", "ca", "br", "mx"}, "north america": {"us", "ca", "mx"},
    "latam": {"br", "mx"}, "latin america": {"br", "mx"}, "south america": {"br"},
}

_ANYWHERE = ("worldwide", "anywhere", "global", "international", "any location", "all countries", "earth")


def aliases(place: str) -> list[str]:
    """All the names we accept for a place, normalised."""
    key = norm(place)
    if not key:
        return []
    for group in _ALIAS_GROUPS:
        if key in group:
            return list(group)
    return [key]


def _has(haystack: str, names: list[str]) -> bool:
    return any(re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", haystack) for n in names)


def place_in(text: str | None, place: str) -> bool:
    """True when `place` (or another name for it) appears in `text` as whole words."""
    return _has(norm(text), aliases(place))


def location_matches(job: Job, query: Query) -> bool:
    """The strict rule every job has to pass.

    * No location asked -> everything passes.
    * On-site / hybrid job -> its location must name the asked city.
    * Remote job -> same rule; and when "include remote" is on, it also passes
      if it is open worldwide or to the asked city/region/country.
    * A job with no location at all is dropped (we can't prove where it is).
    """
    city = query.city
    if not city:
        return True
    from .sources._countries import name_from_any

    country = name_from_any(job.country)
    where = norm(f"{job.location} {country}")
    if job.remote and job.location.startswith("Remote (client in ") and not country:
        # Client residence on a project board is not a worker restriction.
        return True
    if _has(where, aliases(city)):
        return True
    if job.remote and query.include_remote:
        plain = norm(job.location)
        if not plain or plain in ("remote", "work from home", "wfh"):
            # "Remote" with nothing else: accept only if the source says which
            # country, or gives none at all (treated as open to anyone).
            if not job.country:
                return True
        if _has(where, list(_ANYWHERE)):
            return True
        for part in query.region_parts:
            if _has(where, aliases(part)):
                return True
        # "India", "APAC", "Asia only"... when the asked city is in that country/region
        from .sources._countries import country_name, detect_country

        code = detect_country(query)
        if code:
            if _has(where, aliases(country_name(code))):
                return True
            regions = [name for name, codes in _REGIONS.items() if code in codes]
            if _has(where, regions):
                return True
    return False
