"""The web app: a search form, live progress, results, downloads."""

from __future__ import annotations

import os
import secrets
import threading
import time
import uuid
import webbrowser
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

from .. import __version__
from ..browser import browser_problem
from ..engine import SearchRun, start_search
from ..export import WRITERS
from ..models import Query
from ..sources import all_sources

STATIC = Path(__file__).parent / "static"
PASSWORD = os.environ.get("APP_PASSWORD", "")
MAX_RUNNING = int(os.environ.get("MAX_SEARCHES", "3"))
MAX_LIMIT = int(os.environ.get("MAX_JOBS_PER_SOURCE", "100"))
KEEP_SECONDS = 60 * 60

app = FastAPI(title="Job Scraper", version=__version__, docs_url=None, redoc_url=None)
_basic = HTTPBasic(auto_error=False)
_runs: dict[str, SearchRun] = {}
_lock = threading.Lock()


def guard(credentials: HTTPBasicCredentials | None = Depends(_basic)) -> None:
    """When APP_PASSWORD is set, every page asks for it (any user name)."""
    if not PASSWORD:
        return
    if credentials and secrets.compare_digest(credentials.password.encode(), PASSWORD.encode()):
        return
    raise HTTPException(401, "Password required", headers={"WWW-Authenticate": 'Basic realm="Job Scraper"'})


class SearchRequest(BaseModel):
    keyword: str = Field(min_length=1, max_length=120)
    location: str = Field(default="", max_length=120)
    limit: int = Field(default=25, ge=1, le=500)
    days: int = Field(default=0, ge=0, le=365)
    include_remote: bool = False
    details: bool = True
    experience: float | None = Field(default=None, ge=0, le=60)
    freelance: bool = False
    employment: list[str] = Field(default_factory=list, max_length=8)
    work_modes: list[str] = Field(default_factory=list, max_length=4)
    discover_contacts: bool = False
    smart: bool = True
    sources: list[str] = Field(default_factory=list)


def _prune() -> None:
    now = time.time()
    with _lock:
        for run_id in [k for k, r in _runs.items() if r.finished and now - r.ended > KEEP_SECONDS]:
            del _runs[run_id]


def _get(run_id: str) -> SearchRun:
    run = _runs.get(run_id)
    if not run:
        raise HTTPException(404, "This search is no longer in memory. Run it again.")
    return run


@app.get("/", dependencies=[Depends(guard)])
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/healthz")
def health():
    return {"ok": True}


@app.get("/api/sources", dependencies=[Depends(guard)])
def sources():
    problem = browser_problem()
    out = []
    for s in all_sources().values():
        ok, why = s.available()
        if ok and s.kind == "browser" and problem:
            ok, why = False, problem
        out.append({
            "name": s.name, "label": s.label, "home": s.home, "coverage": s.coverage,
            "kind": s.kind, "remote_only": s.remote_only, "freelance": s.freelance, "note": s.note,
            "available": ok, "reason": why,
        })
    return {"sources": out, "version": __version__, "max_limit": MAX_LIMIT}


@app.post("/api/search", dependencies=[Depends(guard)])
def new_search(body: SearchRequest):
    _prune()
    keyword = body.keyword.strip()
    if not keyword:
        raise HTTPException(422, "Type a job title or skill.")
    with _lock:
        running = sum(1 for r in _runs.values() if not r.finished)
        if running >= MAX_RUNNING:
            raise HTTPException(429, "Too many searches are running right now. Try again in a minute.")
        registry = all_sources()
        if set(body.sources) - registry.keys():
            raise HTTPException(422, "Unknown site selected.")
        names = body.sources or list(registry)
        try:
            query = Query(keyword, body.location.strip(), limit=min(body.limit, MAX_LIMIT), days=body.days,
                          include_remote=body.include_remote, details=body.details,
                          experience=body.experience, freelance=body.freelance,
                          employment=tuple(body.employment), work_modes=tuple(body.work_modes),
                          discover_contacts=body.discover_contacts, smart=body.smart)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        run = start_search(query, names)
        run_id = uuid.uuid4().hex[:12]
        _runs[run_id] = run
    return {"id": run_id}


@app.get("/api/search/{run_id}", dependencies=[Depends(guard)])
def progress(run_id: str, since: int = 0):
    run = _get(run_id)
    jobs = run.jobs[since:]
    return {
        "finished": run.finished,
        "total": len(run.jobs),
        "jobs": [j.to_dict() for j in jobs],
        "reports": [r.to_dict() for r in run.reports.values()],
        "log": run.log[-12:],
        "seconds": round((run.ended or time.time()) - run.started, 1),
    }


@app.post("/api/search/{run_id}/stop", dependencies=[Depends(guard)])
def stop(run_id: str):
    _get(run_id).stop.set()
    return {"ok": True}


@app.get("/api/search/{run_id}/export.{ext}", dependencies=[Depends(guard)])
def export(run_id: str, ext: str, contacts_only: bool = False):
    run = _get(run_id)
    if ext not in WRITERS:
        raise HTTPException(404, "Use xlsx, csv or json.")
    jobs = [j for j in run.jobs if not contacts_only or j.emails or j.phones]
    jobs.sort(key=lambda j: -j.relevance)
    writer, mime = WRITERS[ext]
    safe = "".join(c if c.isascii() and c.isalnum() else "-" for c in f"{run.query.keyword}-{run.query.city}").strip("-").lower()
    name = f"jobs-{safe or 'search'}.{ext}"
    return Response(writer(jobs), media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.exception_handler(Exception)
async def crash(request: Request, exc: Exception):
    return JSONResponse({"detail": f"{type(exc).__name__}: {exc}"}, status_code=500)


def serve(host: str = "127.0.0.1", port: int = 8000, open_browser: bool = True) -> None:
    import uvicorn

    shown = "localhost" if host in ("127.0.0.1", "0.0.0.0") else host
    url = f"http://{shown}:{port}"
    print(f"\n  Job Scraper is running at {url}   (Ctrl+C to stop)\n")
    if host == "0.0.0.0" and not PASSWORD:
        print("  Note: reachable from other devices and no APP_PASSWORD is set.\n")
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
