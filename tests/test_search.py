"""Offline regressions for query compilation, the pipeline, contacts and adapters."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import pytest
from bs4 import BeautifulSoup

from jobscraper import engine, experience, filters
from jobscraper.contacts import extract_emails
from jobscraper.discovery import Discovery, _fetch, employer_host
from jobscraper.export import to_csv
from jobscraper.keywords import compile_query, keyword_matches
from jobscraper.models import Job, Query
from jobscraper.sources import Blocked, Source, all_sources


def test_term_boundaries_and_aliases():
    assert not keyword_matches("Java Developer", "JavaScript Developer")
    assert not keyword_matches("C", "C++")
    assert keyword_matches("React developer", "Senior React.js engineer")
    assert keyword_matches("front end developer", "Frontend Engineer")
    assert keyword_matches("QA engineer", "Quality Assurance Automation Engineer")
    assert keyword_matches("HR", "Human Resources Specialist")
    assert keyword_matches("content writer", "Freelance Content Writing")


def test_boolean_and_seeds():
    expression = '(React OR "Next.js") AND developer NOT (senior OR lead)'
    assert keyword_matches(expression, "Next.js Developer")
    assert not keyword_matches(expression, "Lead React Developer")
    assert not keyword_matches('"content writer"', "Content Marketing Writer")
    assert set(compile_query(expression)[1]) == {"react developer", "nextjs developer"}
    for malformed in ('"bad', 'test OR', '(test', 'NOT senior', 'writer OR NOT editor', '()'):
        with pytest.raises(ValueError):
            Query(malformed)


def test_duration():
    assert experience.fits(Job(experience="6 months"), 1)
    assert not experience.fits(Job(experience="6-11 months"), 1)
    assert experience.parse_range("12 months") == (1, None)
    assert experience.from_description("A minimum of 2 years of job security.") is None
    assert experience.from_description("6 months of relevant experience") == (0.5, None)


@pytest.mark.parametrize("text,expected", [
    ("Remote", "remote"), ("WFH", "remote"), ("Hybrid (2 days remote)", "hybrid"),
    ("No work from home", ""), ("On-site only", "on-site"),
    ("Flexible hours", ""), ("Flexible location", "flexible"), ("Remote support", ""),
])
def test_mode(text, expected):
    job = Job(description=text)
    filters.classify(job)
    assert job.work_mode == expected


@pytest.mark.parametrize("kind", filters.EMPLOYMENT)
def test_employment(kind):
    job = Job(job_type=kind)
    filters.classify(job)
    assert filters.fits(job, Query("qa", employment=(kind,)))


def test_group_logic():
    q = Query("writer", employment=("contract", "freelance"), work_modes=("remote",))
    assert q.freelance and q.include_remote
    for job, ok in [(Job(job_type="Contractor", remote=True), True),
                    (Job(title="Freelance writer", remote=True, job_type="Full time"), False),
                    (Job(title="Freelance writer", work_mode="Hybrid", remote=True), False),
                    (Job(title="Writer", remote=True), False)]:
        filters.classify(job)
        assert filters.fits(job, q) == ok


def test_duplicates():
    run = engine.SearchRun(Query("developer"))
    def add(suffix):
        return run.add_job(Job(title="Developer", company="A", location="Surat", url="https://a.com/jobs?" + suffix))
    assert add("positionId=1")
    assert not add("positionId=1&utm_campaign=x")
    assert add("positionId=2")


class Board(Source):
    name = label = "test"

    def search(self, q, ctx):
        yield Job(title="Writer", url="https://example.org/1", description="long " * 100)

    def enrich(self, job, q, ctx):
        job.location = "India"
        job.description = "Freelance WFH"
        job.posted = "Today"


def run(q, board):
    result = engine.SearchRun(q, reports={"test": engine.SourceReport("test", "test")})
    engine.run_source(board, result)
    return result.jobs, result.reports["test"]


def test_enrich_before_filters():
    q = Query("Writer", "Surat, India", employment=("freelance",), work_modes=("remote",), days=1)
    jobs, report = run(q, Board())
    assert report.kept == 1 and jobs[0].work_mode == "remote"
    assert b"freelance" in to_csv(jobs)
    q.details = False
    assert run(q, Board())[1].stale == 1


def test_day_bounds_and_unknown_dates():
    today = datetime.now(timezone.utc).date()
    for days, expected in [(0, False), (6, False), (7, True), (-1, True)]:
        assert engine._too_old(Job(posted=str(today - timedelta(days=days))), 7) == expected
    assert engine._too_old(Job(posted="undated"), 7)
    assert not engine._too_old(Job(), 0)


def test_empty_state_and_blocked_details():
    board = Board()
    board.search = Mock(return_value=[])
    assert run(Query("writer"), board)[1].status == "empty"
    board = Board()
    board.enrich = Mock(side_effect=Blocked("403"))
    jobs, report = run(Query("writer"), board)
    assert jobs and report.detail_errors == 1


def test_contacts():
    assert extract_emails("jobs@gmail.comThanks hr@acme.comContact hr@company.co.in") == ["hr@company.co.in"]
    assert not employer_host(Job(company="Acme", apply_url="https://thirdparty.com/acme"))
    with patch("jobscraper.discovery.socket.getaddrinfo", return_value=[(0, 0, 0, "", ("127.0.0.1", 443))]):
        with pytest.raises(ValueError):
            _fetch("https://acme.com/")
    pages = {"https://acme.com/robots.txt": "User-agent: *\nDisallow: /jobs",
             "https://acme.com/": '<a href="/jobs">Jobs</a><a href="/join">Careers</a> info@acme.com',
             "https://acme.com/join": '<a href="mailto:jobs@acme.com">Send CV</a> hr@others.org'}
    ctx = Mock(stopped=False)
    lookup = Discovery()
    with patch("jobscraper.discovery._fetch", side_effect=pages.__getitem__) as fetch, patch("jobscraper.discovery.time.sleep"):
        for _ in range(2):
            job = Job(company="Acme", company_url="https://acme.com")
            lookup.lookup(job, ctx)
            assert job.emails == ["jobs@acme.com"]
            assert job.contact_source == "https://acme.com/join"
        assert fetch.call_count == 3


def test_feeds():
    sources = all_sources()
    ctx = Mock(stopped=False)
    q = Query("Engineer")
    for name, data in [
        ("greenhouse", {"jobs": [{"title": "Engineer", "absolute_url": "url", "content": "&lt;p&gt;Design&lt;/p&gt;"}]}),
        ("lever", [{"text": "Engineer", "hostedUrl": "url", "descriptionPlain": "Design"}]),
        ("workable", {"jobs": [{"title": "Engineer", "url": "url", "description": "Design"}]}),
        ("ashby", {"jobs": [{"title": "Engineer", "jobUrl": "url", "descriptionPlain": "Design"}]}),
        ("smartrecruiters", {"content": [{"id": 1, "name": "Engineer"}], "totalFound": 1}),
    ]:
        ctx.get_json.return_value = data
        job = next(sources[name].search(q, ctx))
        assert job.title == "Engineer" and job.url
        if name != "smartrecruiters":
            assert job.description == "Design"
    ctx.get_soup.return_value = BeautifulSoup(
        '<div class="wpjb-job-list"><div class="wpjb-grid-row"><div class="wpjb-col-title">'
        '<a href="https://problogger.com/jobs/job/1">Writer</a></div></div></div>', "html.parser")
    assert next(sources["problogger"].search(Query("Writer"), ctx)).title == "Writer"


def test_placement_conflict():
    ctx = Mock()
    ctx.get.return_value = Mock(status_code=200, text="", content=b"""
        <div class="jdl-body"><div class="dyn_text_sec">Apply today</div>
        <ul><li><p class="lbl">Type of Job</p><p class="val">Full Time</p></li>
        <li><p class="lbl">Work Location Type</p><p class="val">Work from Home</p></li></ul></div>""")
    job = Job(title="Freelance Writer")
    q = Query("writer", employment=("freelance",))
    all_sources()["placementindia"].enrich(job, q, ctx)
    filters.classify(job)
    assert job.remote and job.description == "Apply today"
    assert "full-time" in job.employment and not filters.fits(job, q)


def test_optional_company_search(monkeypatch):
    monkeypatch.setenv("JOB_BRAVE_SEARCH_KEY", "fixture")
    ctx = Mock(stopped=False)
    with patch("jobscraper.discovery.requests.get") as get, patch("jobscraper.discovery._lookup") as fetch:
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"web": {"results": [
            {"url": "https://unrelated.com/acme"}, {"url": "https://acme.com/jobs"}]}}
        fetch.return_value = (["jobs@acme.com"], "https://acme.com/jobs")
        job = Job(company="Acme", title="Writer")
        Discovery().lookup(job, ctx)
        fetch.assert_called_once_with("acme.com", ctx)
        assert job.emails == ["jobs@acme.com"]


def test_time_precision():
    now = datetime.now(timezone.utc)
    assert not engine._too_old(Job(posted=(now - timedelta(hours=23)).isoformat()), 1)
    assert engine._too_old(Job(posted=(now - timedelta(hours=25)).isoformat()), 1)
    assert engine._too_old(Job(posted="48 hours ago"), 2)


def test_remote_country_code_and_client():
    from jobscraper.location import location_matches
    query = Query("accountant", "Surat, India", work_modes=("remote",))
    assert location_matches(Job(remote=True, location="Remote", country="IN"), query)
    assert not location_matches(Job(remote=True, location="Remote", country="US"), query)
    assert location_matches(Job(remote=True, location="Remote (client in USA)"), query)


def test_web_query_validation():
    from fastapi import HTTPException
    from jobscraper.web.app import SearchRequest, new_search
    for fields in ({"work_modes": ["maybe"]}, {"employment": ["anything"]}, {"keyword": "X OR"}):
        with pytest.raises(HTTPException) as exc:
            new_search(SearchRequest(**{"keyword": "writer", **fields}))
        assert exc.value.status_code == 422


def test_or_uses_both_sources_of_candidates_before_limit():
    board = Board()
    def postings(q, ctx):
        for i in range(3):
            yield Job(title=q.keyword, url=f"https://board.com/{q.keyword}/{i}")
    board.search = postings
    jobs, _ = run(Query("writer OR editor", limit=2, details=False), board)
    assert [j.title for j in jobs] == ["writer", "editor"]
