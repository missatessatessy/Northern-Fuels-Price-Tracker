# Northern Fuels Price Tracker

A free tracker for prices published at https://northernfuels.im/products. The dashboard and data are hosted with GitHub Pages; scheduled checks run with GitHub Actions. MacroDroid can poll the plain-text notification endpoint.

## Set up the tracker

1. Sign in to GitHub as **missatessatessy**.
2. This repository is currently private. For GitHub Pages on the free plan, change it to **public** under **Settings → General → Danger Zone → Change repository visibility**. Alternatively, keep it private if your GitHub plan supports Pages for private repositories.
3. The project files are uploaded at the repository root.
4. Open **Settings → Pages**. Choose **Deploy from a branch**, branch main, folder /docs, then save.
5. Open **Actions → Monitor Northern Fuels prices → Run workflow** to perform the first check.
6. After the workflow succeeds, the dashboard should be at:
   https://missatessatessy.github.io/Northern-Fuels-Price-Tracker/

The MacroDroid notification endpoint will be:
https://missatessatessy.github.io/Northern-Fuels-Price-Tracker/notify.txt

## What it does

- GitHub Actions checks the supplier page every six hours.
- Successful observations are stored in docs/data.json; the dashboard shows current prices and history.
- When one or more prices decrease, docs/notify.txt is updated with a dated plain-text alert. It stays unchanged until another reduction occurs.
- MacroDroid can remember the last alert text it saw and notify only when the text changes.

## Important verification

The supplier page's live product markup could not be verified during project generation. The scraper uses conservative matching and deliberately fails rather than writing an empty or guessed price list. After the first run, compare docs/data.json with the supplier page before relying on it. If the workflow reports that no prices could be extracted, scripts/track.py will need adapting to the site's live HTML or API.

The scraper records GBP values as published. It does not assume a delivery quantity or calculate a per-litre rate.

## Files

- docs/index.html, docs/style.css, docs/app.js: dashboard
- docs/data.json: price history
- docs/notify.txt: latest price-drop event for MacroDroid
- scripts/track.py: scraper and comparison logic
- .github/workflows/monitor.yml: six-hour schedule

## Run locally

Install requests and beautifulsoup4, then run: python scripts/track.py --output docs/data.json

## MacroDroid 6.2.9 Pro

The project root also includes Northern_Fuels_Price_Monitor.macro.

1. Import the .macro file into MacroDroid.
2. Enable the macro and allow MacroDroid to post notifications.
3. The macro checks the notify.txt URL every six hours. Its first run records the current event as a baseline; later changes trigger a notification.
4. The macro is configured for this repository name and GitHub username. If you choose a different repository name, edit the HTTP Request URL in the macro.

The macro export was assembled using the action and trigger structures from the user's MacroDroid 6.2.9 Pro export and public MacroDroid export examples. It has not been imported and run on the user's phone, so check its first run in MacroDroid's log. The scraper itself also needs a successful live-site verification before relying on alerts.
