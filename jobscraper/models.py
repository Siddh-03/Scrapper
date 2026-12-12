from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Query:
    """What the user asked for."""

    keyword: str
    location: str = ""
    limit: int = 25  # jobs wanted per source, after the location filter
    days: int = 0  # only jobs posted in the last N days; 0 = any age
    include_remote: bool = False  # also keep remote jobs open to the location
    details: bool = True  # open each job to read the full description
    experience: float | None = None  # your years of experience; None = don't filter
    freelance: bool = False  # also search the freelance-project platforms

    @property
    def city(self) -> str:
        """The first part of the location: "Ahmedabad, India" -> "Ahmedabad"."""
        return self.location.split(",")[0].strip()

    @property
    def region_parts(self) -> list[str]:
        """Everything after the first comma: "Ahmedabad, Gujarat, India" -> [Gujarat, India]."""
        return [p.strip() for p in self.location.split(",")[1:] if p.strip()]


@dataclass
class Job:
    """One job post. Sources fill what they can; the engine fills contacts."""

    source: str = ""  # set by the engine from Source.label
    title: str = ""
    company: str = ""
    location: str = ""  # as shown on the post, e.g. "Bengaluru, Karnataka"
    url: str = ""  # link to the post
    description: str = ""  # the JD as plain text
    posted: str = ""  # YYYY-MM-DD when known, else the site's own text
    salary: str = ""
    job_type: str = ""  # Full time, Internship, Contract...
    experience: str = ""
    remote: bool = False
    country: str = ""  # hint for location matching when the post shows only a city
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    apply_url: str = ""  # direct apply link when it differs from url
    extra: dict = field(default_factory=dict)  # private to the source (ids for enrich)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("extra", None)
        return d
