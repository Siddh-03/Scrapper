"""A real browser (Playwright) for the sites that refuse plain requests.

It opens the same public search pages a person would, and reads what the page
loads. Nothing here solves captchas or hides that it is automated: when a site
still says no, the source is reported as blocked.

Settings (environment variables):
  JOBSCRAPER_BROWSER   chrome | msedge | chromium   (default: first one found)
  JOBSCRAPER_HEADLESS  1 to run without a window (many sites block this)
"""

from __future__ import annotations

import json
import os
import sys
import time


def browser_problem() -> str:
    """Empty string when browser sources can run, else the reason they can't."""
    if os.environ.get("JOBSCRAPER_NO_BROWSER") == "1":
        return "browser sources are turned off on this server"
    try:
        import playwright  # noqa: F401
    except ImportError:
        return "Playwright is not installed (pip install playwright)"
    return ""


class Browser:
    def __init__(self, log=None):
        self._log = log or (lambda m: None)
        self._pw = None
        self._browser = None
        self._context = None
        self.channel = ""

    # -- lifecycle -------------------------------------------------------
    def start(self) -> None:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        headless = os.environ.get("JOBSCRAPER_HEADLESS") == "1"
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            headless = True
        wanted = os.environ.get("JOBSCRAPER_BROWSER", "").strip().lower()
        channels = [wanted] if wanted else ["chrome", "msedge", "chromium"]
        # The window is parked off-screen so it does not get in the way.
        args = [] if headless else ["--window-position=-2400,-2400", "--window-size=1366,900"]
        errors = []
        for channel in channels:
            try:
                kw = {} if channel == "chromium" else {"channel": channel}
                self._browser = self._pw.chromium.launch(headless=headless, args=args, **kw)
                self.channel = channel
                break
            except Exception as e:
                errors.append(f"{channel}: {str(e).splitlines()[0][:120]}")
        if not self._browser:
            self._pw.stop()
            raise RuntimeError(
                "no browser could be started (" + "; ".join(errors) + "). "
                "Install Google Chrome, or run: python -m playwright install chromium"
            )
        self._context = self._browser.new_context(
            locale="en-US", viewport={"width": 1366, "height": 900}
        )
        self._context.set_default_timeout(30000)
        self._log(f"[browser] started {self.channel}{' (headless)' if headless else ''}")

    def close(self) -> None:
        for closer in (
            lambda: self._context and self._context.close(),
            lambda: self._browser and self._browser.close(),
            lambda: self._pw and self._pw.stop(),
        ):
            try:
                closer()
            except Exception:
                pass

    # -- helpers for sources --------------------------------------------
    def new_page(self):
        return self._context.new_page()

    @staticmethod
    def capture(page, url_part: str) -> list:
        """Collect the text of every response whose URL contains url_part.

        Call before page.goto(); the returned list fills as responses arrive.
        """
        bucket: list[tuple[str, str]] = []

        def on_response(resp):
            if url_part in resp.url:
                try:
                    bucket.append((resp.url, resp.text()))
                except Exception:
                    pass

        page.on("response", on_response)
        return bucket

    @staticmethod
    def wait_for(bucket: list, page, seconds: float = 20, count: int = 1) -> bool:
        """Wait until the capture bucket has `count` items."""
        end = time.time() + seconds
        while time.time() < end:
            if len(bucket) >= count:
                return True
            page.wait_for_timeout(250)
        return len(bucket) >= count

    @staticmethod
    def fetch(page, url: str, headers: dict | None = None) -> tuple[int, str]:
        """fetch() from inside the page, so it carries the site's own cookies.

        Same-origin only. Returns (status, body text); status 0 on network error.
        """
        result = page.evaluate(
            """async ([url, headers]) => {
                try {
                    const r = await fetch(url, {headers: headers || {}, credentials: 'include'});
                    return [r.status, await r.text()];
                } catch (e) { return [0, String(e)]; }
            }""",
            [url, headers or {}],
        )
        return int(result[0]), str(result[1])

    @classmethod
    def fetch_json(cls, page, url: str, headers: dict | None = None):
        status, text = cls.fetch(page, url, headers)
        if status != 200:
            return status, None
        try:
            return status, json.loads(text)
        except ValueError:
            return status, None
