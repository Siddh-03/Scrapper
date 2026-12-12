"""What every job source looks like, and the helpers it gets."""

from __future__ import annotations

import threading
import time
from typing import Callable, Iterable

import requests
from bs4 import BeautifulSoup

from ..models import Job, Query

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class Blocked(Exception):
    """The site refused us (403/429/captcha). Shown to the user as "blocked"."""


class Context:
    """Handed to a source for one search. Wraps HTTP, logging and the browser."""

    def __init__(
        self,
        source: "Source",
        log: Callable[[str], None] | None = None,
        stop: threading.Event | None = None,
        browser=None,
    ):
        self.source = source
        self._log = log or (lambda msg: None)
        self.stop = stop or threading.Event()
        self.browser = browser  # jobscraper.browser.Browser for kind="browser" sources
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self._last = 0.0

    # -- logging ---------------------------------------------------------
    def log(self, message: str) -> None:
        self._log(f"[{self.source.label}] {message}")

    @property
    def stopped(self) -> bool:
        return self.stop.is_set()

    # -- HTTP ------------------------------------------------------------
    def request(self, method: str, url: str, *, retries: int = 2, timeout: float = 25, **kw):
        """requests call with a polite gap between calls and a retry on 429/5xx.

        Raises Blocked on 401/403/429 so the engine can report it plainly.
        """
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            if self.stopped:
                raise RuntimeError("stopped")
            wait = self.source.delay - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                r = self.session.request(method, url, timeout=timeout, **kw)
            except requests.RequestException as e:
                last_error = e
                time.sleep(1.5 * (attempt + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2.5 * (attempt + 1))
                continue
            if r.status_code in (401, 403, 429):
                raise Blocked(f"HTTP {r.status_code}")
            return r
        raise last_error or RuntimeError("request failed")

    def get(self, url: str, **kw):
        return self.request("GET", url, **kw)

    def post(self, url: str, **kw):
        return self.request("POST", url, **kw)

    def get_json(self, url: str, **kw):
        r = self.get(url, **kw)
        r.raise_for_status()
        return r.json()

    def get_soup(self, url: str, **kw) -> BeautifulSoup:
        r = self.get(url, **kw)
        r.raise_for_status()
        return BeautifulSoup(r.text, "lxml")


class Source:
    """One job board. Subclass it, set the attributes, write search().

    search() is a generator: yield a Job as soon as you have its listing data
    (title, company, location, url). Keep paging until the site runs out; the
    engine stops reading once it has enough. Do NOT filter by location yourself
    beyond passing it to the site's own search: the engine applies the strict
    rule to every job.

    enrich() is optional: it is called only for jobs that passed the location
    filter and still have no description, so put the per-job detail request
    there. Return nothing; change the job in place.
    """

    name = ""  # short id, lowercase, no spaces: "shine"
    label = ""  # shown to the user: "Shine"
    home = ""  # site address, for the UI
    coverage = "Global"  # "India", "Global", "Remote", "USA", "UK", "Australia"...
    kind = "http"  # "http" = plain requests, "browser" = needs Playwright
    remote_only = False  # the board lists only remote jobs
    freelance = False  # a freelance-project platform; used only when the user asks for freelance
    needs_key = ""  # name of the environment variable holding an API key, if any
    delay = 0.4  # seconds between requests to the site
    note = ""  # one line shown in the UI, e.g. a known limit

    def available(self) -> tuple[bool, str]:
        """(usable, reason-if-not). Key-based sources check their key here."""
        if self.needs_key:
            import os

            if not os.environ.get(self.needs_key):
                return False, f"set {self.needs_key} to use it"
        return True, ""

    def search(self, q: Query, ctx: Context) -> Iterable[Job]:
        raise NotImplementedError

    def enrich(self, job: Job, q: Query, ctx: Context) -> None:
        return None
