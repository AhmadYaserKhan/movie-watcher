"""
Movie booking watcher for VOX Cinemas UAE and Reel Cinemas Dubai.

Checks the "bookable" pages of both cinema chains for target movies and
sends an email the first time each movie appears at each cinema.

Runs on GitHub Actions every 15 minutes (see .github/workflows/movie-watch.yml).

Required environment variables (set as GitHub Secrets):
  GMAIL_ADDRESS       - the Gmail account used to SEND the alert
  GMAIL_APP_PASSWORD  - a Gmail "App Password" (not your normal password)
  NOTIFY_EMAIL        - where to send alerts (can be the same as GMAIL_ADDRESS)

Optional:
  TEST_EMAIL=true     - send a test email to verify the pipeline works
"""

import json
import os
import re
import smtplib
import ssl
import sys
from datetime import datetime, timezone
from email.mime.text import MIMEText

import requests

STATE_FILE = "state.json"

# ---------------------------------------------------------------------------
# What to look for. Each movie has regex patterns matched against the
# normalized page text (lowercase, punctuation stripped). A movie "matches"
# if ANY of its patterns is found.
# ---------------------------------------------------------------------------
MOVIES = [
    {
        "id": "spiderman-brand-new-day",
        "name": "Spider-Man: Brand New Day",
        "patterns": [
            r"brand new day",
            r"spider\s*man\s*4",
        ],
    },
    {
        "id": "the-odyssey",
        "name": "The Odyssey",
        "patterns": [
            r"\bodyssey\b",
        ],
    },
]

# ---------------------------------------------------------------------------
# Where to look. Only pages that list BOOKABLE movies (not "coming soon").
# method "requests" = plain HTTP fetch, "playwright" = rendered in a headless
# browser (needed for Reel, whose site is a JavaScript app).
# ---------------------------------------------------------------------------
SOURCES = [
    {
        "id": "vox-whatson",
        "cinema": "VOX Cinemas",
        "label": "VOX Cinemas - Now Showing",
        "url": "https://uae.voxcinemas.com/movies/whatson",
        "method": "requests",
    },
    {
        "id": "vox-earlyaccess",
        "cinema": "VOX Cinemas",
        "label": "VOX Cinemas - Early Access Tickets (advance booking)",
        "url": "https://uae.voxcinemas.com/movies/earlyaccesstickets",
        "method": "requests",
    },
    {
        "id": "reel-showtimes",
        "cinema": "Reel Cinemas",
        "label": "Reel Cinemas - Showtimes",
        "url": "https://reelcinemas.com/en-ae/showtime/",
        "method": "playwright",
    },
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

FAILURE_ALERT_THRESHOLD = 24  # ~6 hours of consecutive failures at 15-min cadence


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def normalize(text: str) -> str:
    """Lowercase and collapse all non-alphanumerics to single spaces."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return {"notified": {}, "failures": {}, "last_run": None}


def save_state(state: dict) -> None:
    state["last_run"] = datetime.now(timezone.utc).isoformat()
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
        f.write("\n")


def fetch_with_requests(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=45)
    resp.raise_for_status()
    return resp.text


def fetch_with_playwright(url: str) -> str:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(user_agent=HEADERS["User-Agent"])
            page.goto(url, wait_until="networkidle", timeout=90_000)
            # Give lazy-loaded movie lists a moment to render.
            page.wait_for_timeout(5_000)
            return page.inner_text("body")
        finally:
            browser.close()


def get_page_text(source: dict) -> str:
    if source["method"] == "playwright":
        return fetch_with_playwright(source["url"])
    return fetch_with_requests(source["url"])


def send_email(subject: str, body: str) -> None:
    sender = os.environ["GMAIL_ADDRESS"]
    password = os.environ["GMAIL_APP_PASSWORD"]
    recipient = os.environ.get("NOTIFY_EMAIL", sender)

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
        server.login(sender, password)
        server.sendmail(sender, [recipient], msg.as_string())
    print(f"[email] Sent: {subject}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    state = load_state()
    notified = state.setdefault("notified", {})
    failures = state.setdefault("failures", {})

    if os.environ.get("TEST_EMAIL", "").lower() == "true":
        send_email(
            "🎬 Movie watcher test - it works!",
            "This is a test email from your cinema booking watcher.\n"
            "It is checking VOX and Reel every 15 minutes for:\n"
            + "\n".join(f"  - {m['name']}" for m in MOVIES)
            + "\n\nYou'll get an email the moment either becomes bookable.",
        )

    hits = []

    for source in SOURCES:
        try:
            print(f"[check] {source['label']} ...")
            text = normalize(get_page_text(source))
            if len(text) < 200:
                raise RuntimeError("page text suspiciously short - possible block/error")
            failures[source["id"]] = 0

            for movie in MOVIES:
                key = f"{movie['id']}@{source['id']}"
                if notified.get(key):
                    continue
                if any(re.search(p, text) for p in movie["patterns"]):
                    print(f"[FOUND] {movie['name']} on {source['label']}")
                    hits.append((movie, source))
                    notified[key] = datetime.now(timezone.utc).isoformat()
                else:
                    print(f"[  -  ] {movie['name']} not on {source['label']} yet")

        except Exception as exc:  # noqa: BLE001 - keep watching other sources
            count = failures.get(source["id"], 0) + 1
            failures[source["id"]] = count
            print(f"[error] {source['label']}: {exc} (consecutive failures: {count})",
                  file=sys.stderr)
            if count == FAILURE_ALERT_THRESHOLD:
                send_email(
                    f"⚠️ Movie watcher: {source['cinema']} checks failing",
                    f"The watcher has failed to read this page {count} times in a row "
                    f"(~{count // 4} hours):\n\n  {source['url']}\n\n"
                    "The site may have changed or is blocking automated checks. "
                    "The bot keeps running, but you may want to check the site manually.",
                )

    # One email per movie, grouping cinemas found in the same run.
    by_movie = {}
    for movie, source in hits:
        by_movie.setdefault(movie["name"], []).append(source)

    for movie_name, sources in by_movie.items():
        lines = [f"{movie_name} just became available for booking! 🎉", ""]
        for s in sources:
            lines.append(f"  • {s['label']}")
            lines.append(f"    {s['url']}")
        lines += ["", "Go grab your seats before the good ones are gone!"]
        cinemas = " & ".join(sorted({s["cinema"] for s in sources}))
        send_email(f"🎬 BOOK NOW: {movie_name} is on sale at {cinemas}!", "\n".join(lines))

    save_state(state)
    print(f"[done] {len(hits)} new hit(s) this run.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
