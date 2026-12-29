"""Command line.

  python -m jobscraper serve                      start the web app
  python -m jobscraper list                       show every source
  python -m jobscraper search "qa engineer" -l "Ahmedabad, India" -o jobs.xlsx
  python -m jobscraper search "python developer" -l "Pune, India" --experience 3 --freelance
"""

from __future__ import annotations

import argparse
import os
import sys


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="jobscraper", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd")

    serve = sub.add_parser("serve", help="start the web app")
    serve.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"),
                       help="127.0.0.1 = this PC only (default); 0.0.0.0 = reachable from other devices")
    serve.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    serve.add_argument("--no-open", action="store_true", help="do not open the browser")

    sub.add_parser("list", help="show every source")

    find = sub.add_parser("search", help="search from the command line")
    find.add_argument("keyword", help='job title or skill, e.g. "qa engineer"')
    find.add_argument("-l", "--location", default="", help='city, optionally with region: "Ahmedabad, India"')
    find.add_argument("-n", "--limit", type=int, default=25, help="jobs per source (default 25)")
    find.add_argument("-d", "--days", type=int, default=0, help="posted within N days (UTC calendar days for date-only listings)")
    find.add_argument("-r", "--remote", action="store_true", help="also include remote jobs open to the location")
    find.add_argument("-e", "--experience", type=float, default=None,
                      help="your years of experience; drops jobs that ask for more or cap below it (optional)")
    find.add_argument("-f", "--freelance", action="store_true", help="also search the freelance-project platforms")
    from .filters import EMPLOYMENT, MODES

    find.add_argument("--employment", action="append", choices=EMPLOYMENT, default=[],
                      help="keep only matching employment types (repeat to select several)")
    find.add_argument("--work-mode", action="append", choices=MODES, default=[],
                      help="keep only matching work modes (repeat to select several)")
    find.add_argument("--discover-contacts", action="store_true", help="check employer websites for hiring emails")
    find.add_argument("--site-search", action="store_true", help="skip smart query expansion and local keyword checks")
    find.add_argument("-s", "--sources", default="", help="comma-separated source names (default: all)")
    find.add_argument("--no-browser", action="store_true", help="skip the sources that need a browser")
    find.add_argument("--no-details", action="store_true", help="faster: do not open each job for the full description")
    find.add_argument("-o", "--out", default="jobs.xlsx", help="output file: .xlsx, .csv or .json (default jobs.xlsx)")
    find.add_argument("-q", "--quiet", action="store_true")

    args = parser.parse_args(argv)
    if not args.cmd:
        args = parser.parse_args(["serve"])

    if args.cmd == "serve":
        from .web.app import serve as run_server

        run_server(args.host, args.port, open_browser=not args.no_open)
        return 0

    from .sources import all_sources

    if args.cmd == "list":
        print(f"{'name':16} {'site':22} {'covers':18} how")
        for s in all_sources().values():
            ok, why = s.available()
            how = "browser" if s.kind == "browser" else "http"
            print(f"{s.name:16} {s.label:22} {s.coverage:18} {how}{'' if ok else '  (' + why + ')'}")
        return 0

    from .engine import search
    from .export import save
    from .models import Query

    names = [n.strip() for n in args.sources.split(",") if n.strip()] or list(all_sources())
    unknown = [n for n in names if n not in all_sources()]
    if unknown:
        print("unknown source(s): " + ", ".join(unknown) + ". Run: python -m jobscraper list", file=sys.stderr)
        return 2
    if args.no_browser:
        names = [n for n in names if all_sources()[n].kind != "browser"]
    try:
        query = Query(args.keyword, args.location, limit=args.limit, days=args.days,
                      include_remote=args.remote, details=not args.no_details,
                      experience=args.experience, freelance=args.freelance,
                      employment=tuple(args.employment), work_modes=tuple(args.work_mode),
                      smart=not args.site_search, discover_contacts=args.discover_contacts)
    except ValueError as exc:
        parser.error(str(exc))
    run = search(query, names, on_log=None if args.quiet else print)
    jobs = sorted(run.jobs, key=lambda j: -j.relevance)
    with_contact = sum(1 for j in jobs if j.emails or j.phones)
    print()
    for r in run.reports.values():
        print(f"  {r.label:22} {r.status:8} {r.kept:4} jobs  {r.message}")
    save(jobs, args.out)
    print(f"\n{len(jobs)} jobs saved to {os.path.abspath(args.out)} ({with_contact} with an email or phone)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
