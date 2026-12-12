"""Runs a search across many sources at once and returns one clean list."""

from __future__ import annotations

import re
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from . import experience
from .contacts import extract_emails, extract_phones
from .location import location_matches
from .models import Job, Query
from .sources import Blocked, Context, Source, all_sources
from .textutil import clean_text, is_iso_date, norm, one_line, parse_posted

# How many listings we are willing to read from one source to find `limit`
# jobs in the right place, as a multiple of the limit.
SCAN_FACTOR = 6
HTTP_WORKERS = 8
_browser_lock = threading.Lock()  # one real browser at a time per machine


@dataclass
class SourceReport:
    name: str
    label: str
    status: str = "waiting"  # waiting, running, done, blocked, error, skipped
    seen: int = 0  # listings read
    kept: int = 0  # jobs that passed the location filter
    wrong_place: int = 0
    wrong_exp: int = 0  # dropped because the experience asked for does not fit
    message: str = ""
    seconds: float = 0.0

    def to_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class SearchRun:
    query: Query
    reports: dict[str, SourceReport] = field(default_factory=dict)
    jobs: list[Job] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    finished: bool = False
    stop: threading.Event = field(default_factory=threading.Event)
    started: float = field(default_factory=time.time)
    ended: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _keys: set = field(default_factory=set)

    def add_log(self, message: str) -> None:
        with self._lock:
            self.log.append(f"{datetime.now().strftime('%H:%M:%S')} {message}")
            del self.log[:-400]

    def add_job(self, job: Job) -> bool:
        """Adds the job unless the same post is already in the list."""
        keys = []
        if job.url:
            keys.append("u:" + _url_key(job.url))
        if job.title and job.company:
            keys.append(f"t:{norm(job.title)}|{norm(job.company)}|{norm(job.location)}")
        with self._lock:
            if any(k in self._keys for k in keys):
                return False
            self._keys.update(keys)
            self.jobs.append(job)
            return True


_TRACKING = re.compile(r"^(utm_|ref|refid|trackingid|position|pagenum|src|source|from|fbclid|gclid|trk)", re.I)


def _url_key(url: str) -> str:
    """The URL without tracking parameters, for spotting the same post twice.

    The rest of the query string stays: some sites keep the job id there.
    """
    parts = urlsplit(url.strip())
    query = sorted((k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k))
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), urlencode(query), ""))


def _too_old(job: Job, days: int) -> bool:
    if not days or not is_iso_date(job.posted):
        return False
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    return job.posted < cutoff


def _finish_job(job: Job, source: Source) -> None:
    job.source = source.label
    job.title = one_line(job.title)
    job.company = one_line(job.company)
    job.location = one_line(job.location)
    job.salary = one_line(job.salary)
    job.job_type = one_line(job.job_type)
    job.experience = one_line(job.experience)
    job.description = clean_text(job.description)
    job.posted = parse_posted(job.posted)
    text = job.description
    if not job.experience:  # show what the description asks for
        asked = experience.from_description(text)
        if asked:
            job.experience = experience.label(asked)
    job.emails = list(dict.fromkeys([*(e.lower() for e in job.emails), *extract_emails(text)]))
    job.phones = list(dict.fromkeys([*job.phones, *extract_phones(text)]))


def run_source(source: Source, run: SearchRun, browser=None) -> None:
    """Read one source until we have enough jobs in the right place."""
    q = run.query
    report = run.reports[source.name]
    report.status = "running"
    ctx = Context(source, log=run.add_log, stop=run.stop, browser=browser)
    t0 = time.time()
    max_seen = max(q.limit * SCAN_FACTOR, 60)
    try:
        for job in source.search(q, ctx):
            if run.stop.is_set():
                break
            if not job or not job.title:
                continue
            report.seen += 1
            job.posted = parse_posted(job.posted)
            if source.remote_only:
                job.remote = True
            if source.freelance and not job.job_type:
                job.job_type = "Freelance"
            # A remote freelance project can be done from anywhere, so the
            # location rule is not applied to it.
            anywhere = source.freelance and job.remote
            if _too_old(job, q.days):
                pass
            elif not anywhere and not location_matches(job, q):
                report.wrong_place += 1
            elif not experience.fits(job, q.experience, use_description=bool(job.description)):
                report.wrong_exp += 1
            else:
                if q.details and len(job.description) < 200:
                    try:
                        source.enrich(job, q, ctx)
                    except Blocked as e:
                        ctx.log(f"details blocked ({e}); keeping listing data")
                    except Exception as e:  # one bad post must not end the source
                        ctx.log(f"details failed for one job: {type(e).__name__}: {e}")
                _finish_job(job, source)
                if not experience.fits(job, q.experience):  # again, now with the full description
                    report.wrong_exp += 1
                elif run.add_job(job):
                    report.kept += 1
            if report.kept >= q.limit or report.seen >= max_seen:
                break
        report.status = "done"
    except Blocked as e:
        report.status = "blocked"
        report.message = f"the site refused the request ({e})"
    except Exception as e:
        if run.stop.is_set():
            report.status = "done"
        else:
            report.status = "error"
            report.message = f"{type(e).__name__}: {e}"[:300]
            run.add_log(f"[{source.label}] {traceback.format_exc(limit=3)}")
    finally:
        report.seconds = round(time.time() - t0, 1)
        if report.status == "done" and not report.message:
            notes = []
            if report.wrong_place:
                notes.append(f"{report.wrong_place} skipped: not in {q.city}")
            if report.wrong_exp:
                notes.append(f"{report.wrong_exp} skipped: experience does not fit")
            report.message = "; ".join(notes)
        run.add_log(
            f"[{source.label}] {report.status}: kept {report.kept} of {report.seen} read"
            + (f" - {report.message}" if report.message else "")
        )


def _run_browser_sources(sources: list[Source], run: SearchRun) -> None:
    from .browser import Browser, browser_problem

    problem = browser_problem()
    if problem:
        for s in sources:
            run.reports[s.name].status = "skipped"
            run.reports[s.name].message = problem
        return
    with _browser_lock:
        if run.stop.is_set():
            return
        try:
            browser = Browser(log=run.add_log)
            browser.start()
        except Exception as e:
            for s in sources:
                run.reports[s.name].status = "skipped"
                run.reports[s.name].message = f"browser did not start: {e}"[:300]
            return
        try:
            for s in sources:
                if run.stop.is_set():
                    break
                run_source(s, run, browser=browser)
        finally:
            browser.close()


def start_search(
    query: Query,
    source_names: list[str] | None = None,
    on_done: Callable[[SearchRun], None] | None = None,
) -> SearchRun:
    """Starts the search in background threads and returns right away."""
    registry = all_sources()
    names = source_names or list(registry)
    run = SearchRun(query=query)
    chosen: list[Source] = []
    for name in names:
        source = registry.get(name)
        if not source:
            continue
        report = SourceReport(name=source.name, label=source.label)
        run.reports[name] = report
        ok, why = source.available()
        if not ok:
            report.status, report.message = "skipped", why
        elif source.freelance and not query.freelance:
            report.status = "skipped"
            report.message = "freelance platform; tick 'include freelance projects' to use it"
        elif source.remote_only and not query.include_remote and query.city:
            report.status = "skipped"
            report.message = "remote-only board; tick 'include remote jobs' to use it"
        else:
            chosen.append(source)

    def work() -> None:
        http = [s for s in chosen if s.kind != "browser"]
        browser = [s for s in chosen if s.kind == "browser"]
        threads = []
        if browser:
            t = threading.Thread(target=_run_browser_sources, args=(browser, run), daemon=True)
            t.start()
            threads.append(t)
        with ThreadPoolExecutor(max_workers=HTTP_WORKERS) as pool:
            list(pool.map(lambda s: run_source(s, run), http))
        for t in threads:
            t.join()
        for report in run.reports.values():
            if report.status in ("waiting", "running"):
                report.status = "done" if not run.stop.is_set() else "skipped"
        run.ended = time.time()
        run.finished = True
        if on_done:
            on_done(run)

    threading.Thread(target=work, daemon=True).start()
    return run


def search(query: Query, source_names: list[str] | None = None, on_log=None) -> SearchRun:
    """Blocking version for the command line."""
    run = start_search(query, source_names)
    shown = 0
    while not run.finished:
        time.sleep(0.3)
        if on_log:
            for line in run.log[shown:]:
                on_log(line)
            shown = len(run.log)
    if on_log:
        for line in run.log[shown:]:
            on_log(line)
    return run
