# Job Scraper

Search 39 sources, filter by role, location, employment type, work mode, experience and posting date, then export jobs and published contacts.

No AI is involved. It is plain Python that reads the job sites directly. Use it in the browser on your own PC, from the command line, or host it and share the link with friends.

## Start it on your PC

You need [Python 3.10+](https://www.python.org/downloads/) and, for LinkedIn / Naukri / Foundit, Google Chrome or Microsoft Edge.

**Windows:** double-click `start.bat`. The first run sets itself up (about a minute), then opens http://localhost:8000.

**macOS / Linux:**

```bash
# terminal
sh start.sh
```

**Or by hand:**

```bash
# terminal
pip install -r requirements.txt
python -m jobscraper serve
```

## Using it

1. Type a job title or skill, for example `QA engineer`.
2. Type the location, city first: `Ahmedabad, India`. Leave it empty to search everywhere.
3. Optional: type your years of experience to hide jobs that ask for more (or cap below it). Leave it empty and nothing is filtered.
4. Choose employment types and work modes. Leave both empty to see all kinds of roles.
5. Pick how many jobs you want per site and how recent they should be.
6. Press **Search**. Results appear as each site answers. Open "Job description" on any job to read the JD.
7. Download everything as **Excel, CSV or JSON**. Tick "Only with email or phone" first if you want just the jobs that have contact details.

### Command line

```bash
# terminal
python -m jobscraper search "qa engineer" -l "Ahmedabad, India" -n 25 -o jobs.xlsx
python -m jobscraper search "python developer" -l "Pune, India" --days 7 --remote -o pune.csv
python -m jobscraper search "accountant" -l "London, UK" -s reed,linkedin,talent
python -m jobscraper search "python developer" -l "Pune, India" --experience 3 --freelance
python -m jobscraper list          # every site and whether it is usable
```

Options: `-n` jobs per site, `-d/--days` posted within N days, `-r/--remote` include remote jobs, `-e/--experience` your years of experience, `-f/--freelance` include freelance projects, `-s` choose sites, `--no-browser` skip the Chrome-based sites, `--no-details` faster run without full descriptions.

### Search examples

Install the updated dependencies with `python -m pip install -r requirements.txt`. The UI and CLI use the same filters.

```bash
python -m jobscraper search "content writer" -l "Surat, India" --employment freelance --work-mode remote --discover-contacts -o writing.csv
python -m jobscraper search "(React OR Next.js) AND developer NOT senior" --employment full-time --employment contract --work-mode hybrid --work-mode remote -e 2 -d 7
python -m jobscraper search "accountant" --employment internship --work-mode on-site -o internship.json
```

- Select any number of employment types (full-time, part-time, contract, temporary, freelance, internship, apprenticeship, volunteer) and work modes (remote, hybrid, on-site, flexible). Match any value within each selected group and require both groups when both are set. Unknown values pass only when their group is unrestricted. A full-time label excludes the post unless full-time is selected or employment is unrestricted. Classification uses structured fields, titles and description clues. Check the original posting for conflicts.
- Smart search supports whole terms, common aliases, quoted phrases, parentheses, implicit AND, and uppercase NOT, AND, OR in that order of precedence. Up to eight positive alternatives are sent as simple searches where supported. The engine checks the expression locally, including the description. Exact titles and title matches rank first among the collected results. Limits apply per source. Turn smart search off with `--site-search` to rely on each adapter's own matching rules.
- Date filters exclude undated and invalid dates. Where timestamps are available, one day means the last 24 hours. Date-only posts use UTC calendar days including today. A single duration like "6 months" is a minimum. A stated range can cap experience.
- The engine reads detail pages before filtering when enabled. Choose `--no-details` for speed at the cost of missing fields. A blocked detail fetch stops further detail attempts on that site for this run. The status `empty` means no candidates reached the engine, which can mean no matches or a changed page. Hover over status chips for details.
- The web API accepts arrays `employment` and `work_modes` using the CLI values, and booleans `smart` (default true) and `discover_contacts` (default false). See `POST /api/search`. Duplicate links are removed within the current run. Separate listing IDs survive even when titles, companies and locations match.

### Configure employer feeds

These public feeds are scoped to individual employers. Set a comma-separated list of board IDs before starting the app to replace the defaults for a provider. Use the exact employer identifier from the hosted careers page. No API key is needed for these feeds.

| Variable | Default boards |
|---|---|
| `GREENHOUSE_BOARDS` | `razorpaysoftwareprivatelimited,stripe` |
| `LEVER_BOARDS` | `zoox` |
| `ASHBY_BOARDS` | `notion,ramp` |
| `SMARTRECRUITERS_BOARDS` | `BoschGroup,AccorHotel` |
| `WORKABLE_BOARDS` | `epignosis` |

For example, set `ASHBY_BOARDS=notion,ramp,openai` in the server environment. The per-source limit is shared by all boards on a provider. ProBlogger uses the current public writing jobs page. Existing users with a saved source selection can enable the new sites under **Sites to search**.

## Sites covered

| Covers | Sites |
|---|---|
| India | Naukri*, Foundit (Monster)*, Shine, TimesJobs, Apna, Internshala, Freshersworld, Hirist, iimjobs, Cutshort, PlacementIndia, WorkIndia |
| Global | LinkedIn*, Adzuna, Talent.com, Wellfound, Built In, Hacker News "Who is hiring" |
| UK | Reed |
| USA | Dice |
| Australia / NZ | SEEK |
| Europe | Arbeitnow |
| Remote only | Remotive, Remote OK, We Work Remotely, Jobicy, Himalayas, Working Nomads, Jobspresso |
| Employer boards | Greenhouse, Lever, Ashby, SmartRecruiters, Workable |
| Writing | ProBlogger |
| Freelance projects | Freelancer.com, Truelancer, Workana, PeoplePerHour |

\* These three refuse plain requests, so the tool opens your Chrome (or Edge) in the background, parked off-screen, and reads the public search pages the way a visitor would. They are slower (a few seconds per site) and you may see a Chrome icon in the taskbar while they run.

There are no built-in MCP integrations. Use authorized connections for providers that require sign-in or restrict automated collection. If a provider blocks a request, use an approved feed or open the original listing manually.

Other things worth knowing:

- Adzuna's public site works for India and Australia; its other country sites show a captcha. With a free key from [developer.adzuna.com](https://developer.adzuna.com/) set as `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`, the tool uses Adzuna's official API instead (written to their documentation, not yet tested with a real key).
- Cutshort and Wellfound only understand common role or skill names. WorkIndia lists mainly blue-collar and entry-level jobs.
- Sites change their pages. When one breaks it is reported as `error` or `blocked` in the results and the others keep working.

## How the location filter works

- Every job has to name the city you typed in its own location. `Bangalore` also matches `Bengaluru`, `Mumbai` matches `Bombay`, `Gurgaon` matches `Gurugram`, and so on. A job listed for several cities passes if yours is one of them.
- A job with no location is dropped.
- Freelance platforms are skipped unless you tick **Also search freelance marketplaces** or select **Freelance**.
- When a location is entered, remote-only boards require **Remote** or **Also search remote boards for this location**. With it ticked, a remote job is kept only if it is open worldwide or to your country or region (for Ahmedabad: "India", "Asia", "APAC"). "USA only" is dropped. A remote post that states no restriction at all is kept.
- The status line under the search shows, per site, how many posts were skipped for being in the wrong place.

## Experience filter (optional)

Type your years of experience and a job is dropped only when it clearly does not fit: it asks for more than you have, or its range ends below it. "2-7 Yrs" fits someone with 3 years, and does not fit 1 or 8.

- The number comes from the site's experience field when there is one, otherwise from the first requirement written in the description ("3+ years of experience", "minimum 5 years").
- A job that states no experience is always kept.
- Naukri and Foundit also get your number in their own search, so they return more matching jobs. On other sites the tool reads up to six times the number you asked for to find enough that fit, which makes filtered searches slower.

## Freelance projects

**Also search freelance marketplaces** adds project boards. **Freelance** under employment type also filters ordinary job boards for freelance posts. Remote projects may display the client's country. Only worker location restrictions should affect eligibility.

## Contact details

Published fields and job descriptions are checked for emails and phone numbers. Email suffix validation uses an offline public suffix list. This does not establish deliverability. The scraper sends no applications.

With **Find hiring emails on employer websites** or `--discover-contacts`, a matching job without an email triggers a lookup. The scraper considers published employer links, direct application links and company domains mentioned in the description. It matches brand and domain names, which can miss unrelated brand names or namesakes. Configure known exceptions with the server variable `JOB_COMPANY_SITES`, a JSON object mapping exact company names to HTTPS homepages.

- The lookup reads robots.txt, the homepage and up to three same-host careers, jobs or contact pages. It stores only published hiring aliases matching the domain. Lookups are cached per search, with a maximum of 30 hosts. Private addresses, redirects, failed TLS and unavailable DNS are skipped. Direct outbound HTTPS and DNS are required.
- If configured, `JOB_BRAVE_SEARCH_KEY` enables an optional Brave Search API fallback for missing websites. This sends up to 20 distinct employer names per search to the provider and may use billable quota. Leave it unset to disable third-party lookup. Keep keys in the server environment.
- Review the **Email source** link before contacting a company. A general recruitment mailbox may not accept a particular application. Use the stated application procedure.

## Share it with friends

**Same Wi-Fi.** Start it so other devices can reach it, then give them `http://<your-PC-IP>:8000`:

```bash
# terminal
python -m jobscraper serve --host 0.0.0.0
```

**Over the internet from your PC.** Run the command above with a password and put a tunnel in front (for example `cloudflared tunnel --url http://localhost:8000` or ngrok). Your PC has to stay on. This keeps every site working because requests still come from your home connection.

**Hosted.** The `Dockerfile` builds the whole app, including Chromium:

```bash
# terminal
docker build -t jobscraper .
docker run -p 8000:8000 -e APP_PASSWORD=pick-a-password jobscraper
```

Any host that runs a Dockerfile works (Render, Railway, Fly.io, a VPS). Two cautions: job sites block data-centre addresses more often than home ones, so LinkedIn, Naukri and Foundit may show as blocked on a server; and Chromium needs about 1 GB of memory, so on a small plan set `JOBSCRAPER_NO_BROWSER=1`. The Docker image has not been built or run yet on this machine (Docker is not installed here).

Set a password whenever the app is reachable from outside your PC, otherwise anyone with the link can run searches through your server.

### Settings (environment variables)

| Name | What it does |
|---|---|
| `APP_PASSWORD` | Ask every visitor for this password (any user name) |
| `PORT`, `HOST` | Where the server listens (default `127.0.0.1:8000`) |
| `MAX_SEARCHES` | Searches allowed at the same time (default 3) |
| `MAX_JOBS_PER_SOURCE` | Upper limit for "jobs per site" (default 100) |
| `JOBSCRAPER_NO_BROWSER=1` | Turn off the Chrome-based sites |
| `JOBSCRAPER_BROWSER` | `chrome`, `msedge` or `chromium` (default: first one found) |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Use Adzuna's official API |

## Use it fairly

The tool reads public job listings at a slow, polite pace and does not log in anywhere. Job sites' terms generally restrict automated collection, so keep it to personal job hunting, keep the per-site numbers modest, and do not resell or republish what it collects. Emails and phone numbers in posts belong to real people: use them to apply for that job, not for bulk mailing.

## Project layout

```
jobscraper/
  models.py      the Job and Query records
  engine.py      runs the sites in parallel, filters, removes duplicates
  location.py    the strict location rule
  contacts.py    email / phone extraction
  discovery.py   optional employer contact lookup
  filters.py     employment and work-mode classification
  keywords.py    Boolean search and aliases
  experience.py  the optional experience filter
  export.py      Excel, CSV, JSON
  browser.py     Playwright wrapper for the Chrome-based sites
  sources/       source adapters
  web/           the web app (FastAPI + one HTML page)
tests/           offline tests:  python -m pip install pytest && python -m pytest -q
                 try one site:   python tests/try_source.py shine "qa engineer" "Pune" 5
```

To add a site, copy a small source such as `jobscraper/sources/shine.py`, change the class, and it is picked up automatically.
