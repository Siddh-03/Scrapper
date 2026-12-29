"""Offline tests for the parts that decide what the user sees. Run: python tests/test_core.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobscraper import engine, experience  # noqa: E402
from jobscraper.contacts import extract_emails, extract_phones  # noqa: E402
from jobscraper.export import to_csv, to_json, to_xlsx  # noqa: E402
from jobscraper.location import location_matches  # noqa: E402
from jobscraper.models import Job, Query  # noqa: E402
from jobscraper.sources import Source, all_sources  # noqa: E402
from jobscraper.textutil import html_to_text, keyword_matches, parse_posted  # noqa: E402


def test_emails():
    text = "Send CV to HR@Acme.co.in or careers [at] foo [dot] com. logo@2x.png noreply@acme.com"
    assert extract_emails(text) == ["hr@acme.co.in", "careers@foo.com"]


def test_phones_found():
    text = "Call: 022-4567 8901 or WhatsApp +91 98765 43210. Mobile 9876501234."
    assert extract_phones(text) == ["+91 98765 43210", "022-4567 8901", "9876501234"]


def test_phones_ignore_money_and_years():
    text = "Salary 1200000 - 1800000 per year, CTC 15,00,000, batch 2019-2024, ref 1234567890123, 5-10 years"
    assert extract_phones(text) == []


def test_location_is_strict():
    q = Query("qa", "Bangalore, India")
    assert location_matches(Job(location="Bengaluru South, Karnataka"), q)
    assert location_matches(Job(location="Mumbai, Bangalore"), q)
    assert not location_matches(Job(location="Pune"), q)
    assert not location_matches(Job(location=""), q)
    assert not location_matches(Job(location="Worldwide", remote=True), q)  # remote not asked for


def test_location_remote_rules():
    q = Query("qa", "Bangalore, India", include_remote=True)
    assert location_matches(Job(location="Worldwide", remote=True), q)
    assert location_matches(Job(location="Remote - India", remote=True), q)
    assert location_matches(Job(location="APAC", remote=True), q)
    assert not location_matches(Job(location="USA only", remote=True), q)
    assert not location_matches(Job(location="Europe", remote=True), q)
    assert not location_matches(Job(location="Pune", remote=False), q)


def test_no_location_keeps_everything():
    assert location_matches(Job(location="Anywhere at all"), Query("qa", ""))


def test_text_helpers():
    assert html_to_text("<p>Hi <b>there</b></p><ul><li>one</li><li>two</li></ul>") == "Hi there\n- one\n- two"
    assert keyword_matches("qa engineer", "Senior QA Automation Engineer")
    assert not keyword_matches("qa engineer", "Software Engineer")
    assert parse_posted("2026-12-01T10:00:00Z") == "2026-12-01"
    assert parse_posted(1797049208000) == parse_posted(1797049208)
    assert parse_posted("some odd text") == "some odd text"


def test_exports():
    jobs = [Job(source="X", title="=cmd()", company="A", location="B", url="https://example.org/1",
                description="line\nline", emails=["a@b.co"], phones=["+91 98765 43210"])]
    assert b"a@b.co" in to_csv(jobs)
    assert b'"emails"' in to_json(jobs)
    assert to_xlsx(jobs)[:2] == b"PK"


def test_sources_load():
    sources = all_sources()
    assert len(sources) >= 10
    for s in sources.values():
        assert s.name and s.label and s.kind in ("http", "browser")


def test_experience_labels():
    assert experience.parse_range("2-7 Yrs") == (2, 7)
    assert experience.parse_range("1 to 3 Yrs") == (1, 3)
    assert experience.parse_range("5+ years") == (5, None)
    assert experience.parse_range("Fresher") == (0, 1)
    assert experience.parse_range("Upto 2 years") == (0, 2)
    assert experience.parse_range("Mid-Senior level") is None
    assert experience.parse_range("") is None


def test_experience_from_description():
    read = experience.from_description
    assert read("We need 3+ years of experience in Python.") == (3, None)
    assert read("Founded 20 years ago. Requires 2-4 years of relevant experience.") == (2, 4)
    assert read("With over 25 years of experience serving clients, we want at least 2 years.") == (2, None)
    assert read("Great team, 2 weeks of leave") is None


def test_experience_is_optional_and_lenient():
    job = Job(experience="2-7 Yrs")
    assert experience.fits(job, None)  # not set -> nothing is filtered
    assert experience.fits(job, 3)
    assert not experience.fits(job, 1)
    assert not experience.fits(job, 8)
    assert experience.fits(Job(), 3)  # the post says nothing -> kept
    assert not experience.fits(Job(description="Needs 5+ years of experience"), 3)


class _FakeGigs(Source):
    name, label, freelance = "fakegigs", "Fake gigs", True

    def search(self, q, ctx):
        yield Job(title="Remote gig", url="https://example.org/a", remote=True, location="Remote",
                  description="Needs 6+ years of experience")
        yield Job(title="Remote gig two", url="https://example.org/b", remote=True, location="Remote")
        yield Job(title="On-site gig", url="https://example.org/c", remote=False, location="Leeds, UK")


def _run(query):
    source = _FakeGigs()
    run = engine.SearchRun(query=query)
    run.reports[source.name] = engine.SourceReport(source.name, source.label)
    engine.run_source(source, run)
    return [j.title for j in run.jobs], run.reports[source.name]


def test_freelance_projects_skip_the_location_rule_only_when_remote():
    titles, _ = _run(Query("gig", "Ahmedabad, India", freelance=True, details=False))
    assert titles == ["Remote gig", "Remote gig two"]


def test_experience_filter_in_engine():
    titles, report = _run(Query("gig", "Ahmedabad, India", freelance=True, details=False, experience=2))
    assert titles == ["Remote gig two"] and report.wrong_exp == 1


def test_freelance_sources_need_the_switch():
    names = [s.name for s in all_sources().values() if s.freelance]
    assert len(names) >= 3
    run = engine.search(Query("x", "Ahmedabad"), names)
    assert all(r.status == "skipped" for r in run.reports.values()) and not run.jobs


if __name__ == "__main__":  # works without pytest:  python tests/test_core.py
    failed = 0
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            try:
                _fn()
                print("ok  ", _name)
            except Exception as e:  # noqa: BLE001
                failed += 1
                print("FAIL", _name, repr(e))
    sys.exit(1 if failed else 0)
