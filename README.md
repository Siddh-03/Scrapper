# Job Scraper

Search 29 job sites and 4 freelance platforms at once for a job title, keep only the jobs in the location you type, and get for each one: the link to the post, the full job description, and the contact email / phone number when the post contains one.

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
4. Optional: tick **Include freelance projects** to add projects from the freelance platforms.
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
| Freelance projects | Freelancer.com, Truelancer, Workana, PeoplePerHour |

\* These three refuse plain requests, so the tool opens your Chrome (or Edge) in the background, parked off-screen, and reads the public search pages the way a visitor would. They are slower (a few seconds per site) and you may see a Chrome icon in the taskbar while they run.

**Not covered: Indeed, Glassdoor, Instahyre, Careerjet, Upwork, Guru.** They put a Cloudflare / captcha check in front of every visit, including from a real browser. The tool does not try to break those checks. Many of the same posts show up through LinkedIn, Adzuna and Talent.com.

Other things worth knowing:

- Adzuna's public site works for India and Australia; its other country sites show a captcha. With a free key from [developer.adzuna.com](https://developer.adzuna.com/) set as `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`, the tool uses Adzuna's official API instead (written to their documentation, not yet tested with a real key).
- Cutshort and Wellfound only understand common role or skill names. WorkIndia lists mainly blue-collar and entry-level jobs.
- Sites change their pages. When one breaks it is reported as `error` or `blocked` in the results and the others keep working.

## How the location filter works

- Every job has to name the city you typed in its own location. `Bangalore` also matches `Bengaluru`, `Mumbai` matches `Bombay`, `Gurgaon` matches `Gurugram`, and so on. A job listed for several cities passes if yours is one of them.
- A job with no location is dropped.
- Freelance platforms are skipped unless you tick **Include freelance projects**.
- Remote-only boards are skipped unless you tick **Include remote jobs**. With it ticked, a remote job is kept only if it is open worldwide or to your country or region (for Ahmedabad: "India", "Asia", "APAC"). "USA only" is dropped. A remote post that states no restriction at all is kept.
- The status line under the search shows, per site, how many posts were skipped for being in the wrong place.

## Experience filter (optional)

Type your years of experience and a job is dropped only when it clearly does not fit: it asks for more than you have, or its range ends below it. "2-7 Yrs" fits someone with 3 years, and does not fit 1 or 8.

- The number comes from the site's experience field when there is one, otherwise from the first requirement written in the description ("3+ years of experience", "minimum 5 years").
- A job that states no experience is always kept.
- Naukri and Foundit also get your number in their own search, so they return more matching jobs. On other sites the tool reads up to six times the number you asked for to find enough that fit, which makes filtered searches slower.

## Freelance projects (optional)

Tick **Include freelance projects** and the four freelance platforms are searched as well. These are remote projects you bid on, so the location rule is not applied to them; the "salary" column shows the client's budget (fixed price or per hour) and the job type says "Freelance". To see only freelance work, open "Sites to search", press Clear and tick just the Freelance group.

## Contact details

Emails and phone numbers are pulled from the text of the job post (and from recruiter fields when a site publishes them). Most posts on the big boards do not include any, so expect contacts on roughly one job in ten; smaller Indian boards and Hacker News have them more often. Nothing is guessed or looked up elsewhere.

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
  experience.py  the optional experience filter
  export.py      Excel, CSV, JSON
  browser.py     Playwright wrapper for the Chrome-based sites
  sources/       one file per job site
  web/           the web app (FastAPI + one HTML page)
tests/           offline tests:  python tests/test_core.py
                 try one site:   python tests/try_source.py shine "qa engineer" "Pune" 5
```

To add a site, copy a small source such as `jobscraper/sources/shine.py`, change the class, and it is picked up automatically.
