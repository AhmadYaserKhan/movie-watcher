# 🎬 Dubai Cinema Booking Watcher

Checks **VOX Cinemas UAE** and **Reel Cinemas Dubai** every 15 minutes and emails you the moment these movies open for booking:

- **Spider-Man: Brand New Day** (releases July 31, 2026)
- **The Odyssey** (releases July 17, 2026)

It watches the pages where movies only appear once they are actually bookable: VOX "Now Showing", VOX "Early Access Tickets" (advance sales — usually where blockbusters appear first), and Reel's showtimes page. It runs for free, 24/7, on GitHub Actions — no server or always-on PC needed.

## Setup (about 10 minutes, one time)

### 1. Create a Gmail App Password

The bot sends email through your Gmail account using an "App Password" (a special password just for apps — your real password is never used).

1. Go to https://myaccount.google.com/security and make sure **2-Step Verification** is turned ON (App Passwords require it).
2. Go to https://myaccount.google.com/apppasswords
3. Enter a name like `movie-watcher` and click **Create**.
4. Copy the 16-character password it shows you (you won't see it again).

### 2. Create the GitHub repository

1. Sign in at https://github.com (create a free account if needed).
2. Click **New repository**, name it e.g. `movie-watcher`, set it to **Public** (public repos get unlimited free Actions minutes — private ones would run out with 15-minute checks), and create it.
3. Upload the files from this folder, keeping the folder structure:
   - `check_movies.py`
   - `requirements.txt`
   - `README.md`
   - `.github/workflows/movie-watch.yml` ← the folder path matters!

   Easiest way: on the repo page click **Add file → Upload files** and drag the whole folder contents in. If the `.github` folder doesn't upload, click **Add file → Create new file**, type `.github/workflows/movie-watch.yml` as the filename (GitHub creates the folders), and paste the file's contents.

### 3. Add your secrets

In your repo: **Settings → Secrets and variables → Actions → New repository secret**. Add these three:

| Secret name | Value |
|---|---|
| `GMAIL_ADDRESS` | your Gmail address (the sender) |
| `GMAIL_APP_PASSWORD` | the 16-character app password from step 1 (no spaces) |
| `NOTIFY_EMAIL` | the email address to receive alerts (can be the same Gmail) |

Secrets are encrypted and never visible in the public repo.

### 4. Turn it on and test

1. Go to the **Actions** tab of your repo and click **"I understand my workflows, enable them"** if prompted.
2. Click **Movie Booking Watcher** in the left sidebar → **Run workflow** → tick **"Send a test email"** → **Run workflow**.
3. Within a couple of minutes you should get a test email. If yes — you're done! The bot now runs automatically every ~15 minutes.

## How you'll be notified

The moment a movie appears on any of the watched pages, you get an email like:

> **🎬 BOOK NOW: The Odyssey is on sale at VOX Cinemas!**

with a direct link to the booking page. You're emailed **once per movie per cinema** (no spam every 15 minutes) — the bot remembers what it already told you via `state.json`, which it commits back to the repo.

## Good to know

- **Timing:** GitHub's scheduler sometimes delays runs by 5–20 minutes during busy periods. Still plenty fast for booking tickets.
- **If a site breaks:** if a cinema page fails to load ~24 times in a row (~6 hours), you get a warning email so you know to check manually.
- **Auto-disable:** GitHub pauses scheduled workflows after 60 days of repo inactivity; the workflow makes a tiny "keep-alive" commit before that happens, so it keeps running.
- **Stopping the bot:** once you've booked your tickets, go to Actions → Movie Booking Watcher → "..." menu → **Disable workflow**.
- **Watching different movies later:** edit the `MOVIES` list at the top of `check_movies.py`.
