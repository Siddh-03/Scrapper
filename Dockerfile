# Job Scraper as a web app. Build: docker build -t jobscraper .
# Run:   docker run -p 8000:8000 -e APP_PASSWORD=choose-one jobscraper
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PORT=8000

WORKDIR /app
COPY requirements.txt .
# Chromium + a virtual screen, so the browser-based sites (LinkedIn, Naukri,
# Foundit) can run on a server. Set JOBSCRAPER_NO_BROWSER=1 to switch them off
# on small machines (they need roughly 1 GB of memory).
RUN pip install -r requirements.txt \
    && apt-get update \
    && apt-get install -y --no-install-recommends xvfb xauth \
    && python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

COPY jobscraper ./jobscraper

EXPOSE 8000
CMD ["sh", "-c", "xvfb-run -a python -m jobscraper serve --host 0.0.0.0 --port ${PORT} --no-open"]
