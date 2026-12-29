"""Public writing job listings and their JobPosting metadata."""
from ..keywords import keyword_matches
from ..models import Job
from ..textutil import html_to_text
from ._ld import apply_posting, find_posting
from .base import Source


class ProBlogger(Source):
    name, label, home = "problogger", "ProBlogger", "https://problogger.com/jobs/"
    local_search = True
    note = "Current writing jobs on the public listing page."
    delay = 1.0

    def search(self, q, ctx):
        page = ctx.get_soup(self.home)
        if not page.select_one(".wpjb-job-list"):
            raise ValueError("Missing ProBlogger listings container")
        for card in page.select(".wpjb-job-list .wpjb-grid-row"):
            link = card.select_one(".wpjb-col-title a[href]")
            if not link or not link["href"].startswith(self.home + "job/"):
                continue

            def field(selector):
                node = card.select_one(selector)
                return node.get_text(" ", strip=True) if node else ""

            title = link.get_text(" ", strip=True)
            if not q.smart and not keyword_matches(q.keyword, title):
                continue
            yield Job(title=title, url=link["href"],
                      company=field(".wpjb-col-title .wpjb-sub"),
                      location=field(".pb-custom-remote .wpjb-line-major"),
                      job_type=field(".pb-custom-remote .wpjb-sub"))

    def enrich(self, job, q, ctx):
        page = ctx.get_soup(job.url)
        if not apply_posting(job, find_posting(page)):
            job.description = "\n".join(html_to_text(str(x)) for x in page.select(".wpjb-text"))
