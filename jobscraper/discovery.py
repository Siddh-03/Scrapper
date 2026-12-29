"""Opt-in, bounded lookup of hiring mailboxes on employer websites."""
import ipaddress
import json
import os
import re
import socket
import threading
import time
from concurrent.futures import Future
from dataclasses import replace
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
import urllib3
from bs4 import BeautifulSoup

from .contacts import domain_parts, extract_emails
from .textutil import norm

_AGENT = "JobScraper"
_HIRING = re.compile(r"^(?:jobs?|careers?|hr|talent|hiring|recruit(?:er|ment|ing)?|joinus|people|apply)(?:[._+-].*)?$")
_LINKS = re.compile(r"\b(?:careers?|jobs?|join us|work with us|contact(?: us)?|hiring|recruitment)\b", re.I)
_MAX_BYTES = 1_000_000


def _host(url):
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if (parsed.scheme != "https" or parsed.username is not None or parsed.port not in (443, None)
            or not re.fullmatch(r"[a-z0-9.-]+", host) or not domain_parts(host).suffix):
        return ""
    return host


def _domain(host):
    parts = domain_parts(host)
    return f"{parts.domain}.{parts.suffix}"


def employer_host(job):
    name = re.sub("[^a-z0-9]", "", norm(job.company))
    overrides = json.loads(os.environ.get("JOB_COMPANY_SITES", "{}"))
    if job.company in overrides:
        return _host(overrides[job.company])
    links = re.findall(r"https?://[a-zA-Z0-9.-]+", job.description)[:10]
    for url in (job.company_url, job.apply_url, job.url, *links):
        if not isinstance(url, str) or not url:
            continue
        if url.startswith("http://"):
            url = "https://" + url[7:]
        elif "://" not in url:
            url = "https://" + url
        host = _host(url)
        if not host:
            continue
        brand = domain_parts(host).domain.replace("-", "")
        if len(brand) >= 3 and (name == brand or name in (brand + "inc", brand + "ltd", brand + "pvtltd",
                                                          brand + "group", brand + "softwareprivatelimited")):
            return host
    return ""


def _search_host(job, token):
    """Optional fallback. Only the company name goes to the search provider."""
    response = requests.get("https://api.search.brave.com/res/v1/web/search",
                            params={"q": f'"{job.company[:120]}" official careers', "count": 5},
                            headers={"X-Subscription-Token": token}, timeout=6, allow_redirects=False)
    if response.status_code != 200:
        return ""
    for result in response.json().get("web", {}).get("results", []):
        host = employer_host(replace(job, company_url=result.get("url", "")))
        if host:
            return host
    return ""


def _fetch(url):
    """Pin a public address for the TLS connection. Never follow a redirect implicitly."""
    host = _host(url)
    if not host:
        raise ValueError("Expected a public HTTPS website")
    addresses = [ipaddress.ip_address(info[4][0]) for info in
                 socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
    if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved for ip in addresses):
        raise ValueError("Non-public website address")
    parsed = urlsplit(url)
    path = parsed.path or "/"
    with urllib3.HTTPSConnectionPool(str(addresses[0]), port=443, server_hostname=host,
                                     assert_hostname=host, cert_reqs="CERT_REQUIRED") as pool:
        response = pool.urlopen("GET", path, redirect=False, retries=False, preload_content=False,
                                timeout=urllib3.Timeout(connect=3, read=4),
                                headers={"Host": host, "User-Agent": _AGENT, "Accept-Encoding": "identity"})
        try:
            if response.status == 404:
                return ""
            if response.status != 200 or response.headers.get("Content-Encoding", "identity") != "identity":
                raise ValueError(f"Contact lookup stopped at HTTP {response.status}")
            return response.read(_MAX_BYTES, decode_content=False).decode("utf-8", "replace")
        finally:
            response.close()


def _lookup(host, ctx):
    root = f"https://{host}/"
    policy = RobotFileParser()
    policy.parse(_fetch(root + "robots.txt").splitlines())
    delay = max(0.5, policy.crawl_delay(_AGENT) or 0)
    if delay > 5:
        return [], ""
    queue = [root]
    visited = set()
    while queue and len(visited) < 4 and not ctx.stopped:
        url = queue.pop(0)
        if url in visited or not policy.can_fetch(_AGENT, url):
            continue
        visited.add(url)
        time.sleep(delay)
        if ctx.stopped:
            break
        soup = BeautifulSoup(_fetch(url), "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = [soup.get_text(" ", strip=True)]
        for a in soup.select("a[href]"):
            href = a["href"].strip()
            if href.lower().startswith("mailto:"):
                text.append(href[7:].split("?")[0])
            elif url == root and _LINKS.search(a.get_text(" ", strip=True) + " " + href):
                link = urljoin(root, href).split("?")[0].split("#")[0]
                if _host(link) == host:
                    queue.append(link)
        emails = [e for e in extract_emails("\n".join(text))
                  if _HIRING.fullmatch(e.split("@")[0]) and _domain(e.split("@")[1]) == _domain(host)]
        if emails:
            return emails, url
        if url == root:
            queue.sort(key=lambda link: "contact" in link.lower())
            queue.extend(root + part for part in ("careers", "jobs", "contact"))
    return [], ""


class Discovery:
    """Share one result per host across all workers in the same search."""
    def __init__(self):
        self.cache = {}
        self.searches = {}
        self.lock = threading.Lock()

    def _search(self, job, token, ctx):
        key = norm(job.company)
        with self.lock:
            owner = key not in self.searches
            if owner and len(self.searches) >= 20:
                return ""
            pending = self.searches.setdefault(key, Future())
        if owner:
            try:
                pending.set_result(_search_host(job, token))
            except Exception:
                pending.set_result("")
                ctx.log("Could not look up the employer website")
        return pending.result()

    def lookup(self, job, ctx):
        try:
            host = employer_host(job)
            token = os.environ.get("JOB_BRAVE_SEARCH_KEY")
            if not host and token and job.company.strip():
                host = self._search(job, token, ctx)
            if not host:
                return
            job.company_url = f"https://{host}/"
            with self.lock:
                owner = host not in self.cache
                if owner and len(self.cache) >= 30:
                    return
                future = self.cache.setdefault(host, Future())
            if owner:
                try:
                    future.set_result(_lookup(host, ctx))
                except Exception as exc:
                    future.set_result(([], ""))
                    ctx.log(f"Contact lookup skipped for {host}: {exc}")
            emails, source = future.result()
            if emails:
                job.emails = list(emails)
                job.contact_source = source
        except (TypeError, ValueError, AttributeError) as exc:
            ctx.log(f"Invalid employer site: {exc}")
