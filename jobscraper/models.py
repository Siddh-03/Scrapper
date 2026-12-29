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

    employment: tuple[str, ...] = ()
    work_modes: tuple[str, ...] = ()
    discover_contacts: bool = False
    smart: bool = True

    def __post_init__(self):
        from .filters import EMPLOYMENT, MODES
        from .keywords import compile_query

        if set(self.employment) - EMPLOYMENT.keys() or set(self.work_modes) - MODES.keys():
            raise ValueError("Unknown employment type or work mode.")
        if self.limit < 1 or self.days < 0 or (self.experience is not None and not 0 <= self.experience <= 60):
            raise ValueError("Check the job limit, days and experience.")
        if not self.keyword.strip():
            raise ValueError("Enter a keyword.")
        if self.smart:
            compile_query(self.keyword)
        if "remote" in self.work_modes:
            self.include_remote = True
        if "freelance" in self.employment:
            self.freelance = True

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

    employment: list[str] = field(default_factory=list)
    work_mode: str = ""
    company_url: str = ""
    contact_source: str = ""
    relevance: int = 0

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("extra", None)
        return d
