"""Offline tests for the parts that decide what the user sees. Run: python tests/test_core.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobscraper.contacts import extract_emails, extract_phones  # noqa: E402
from jobscraper.export import to_csv, to_json, to_xlsx  # noqa: E402
from jobscraper.location import location_matches  # noqa: E402
from jobscraper.models import Job, Query  # noqa: E402
from jobscraper.sources import all_sources  # noqa: E402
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
