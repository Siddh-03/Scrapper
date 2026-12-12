"""Try one source by hand:  python tests/try_source.py shine "qa engineer" "Bangalore" [limit]"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from jobscraper.engine import search  # noqa: E402
from jobscraper.models import Query  # noqa: E402

name, keyword = sys.argv[1], sys.argv[2]
location = sys.argv[3] if len(sys.argv) > 3 else ""
limit = int(sys.argv[4]) if len(sys.argv) > 4 else 5
remote = "--remote" in sys.argv
run = search(Query(keyword, location, limit=limit, include_remote=remote), [name], on_log=print)
for job in run.jobs:
    print("-" * 70)
    print(job.title, "|", job.company, "|", job.location, "| remote" if job.remote else "")
    print("  url:", job.url)
    print("  posted:", job.posted, "| salary:", job.salary, "| type:", job.job_type, "| exp:", job.experience)
    print("  emails:", job.emails, "phones:", job.phones)
    print("  jd:", len(job.description), "chars:", job.description[:160].replace("\n", " / "))
print("=" * 70)
for r in run.reports.values():
    print(r.to_dict())
