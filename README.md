# Northern Fuels Price Tracker

Tracks visible **Heating Oil** package prices at https://northernfuels.im/products. GitHub Pages hosts the dashboard and data; GitHub Actions checks the supplier page every six hours.

## Published addresses

- Dashboard: https://missatessatessy.github.io/Northern-Fuels-Price-Tracker/
- Data: https://missatessatessy.github.io/Northern-Fuels-Price-Tracker/data.json
- MacroDroid alert text: https://missatessatessy.github.io/Northern-Fuels-Price-Tracker/notify.txt

## Collection method

The supplier page renders prices dynamically. The scraper uses Playwright/Chromium, selects the Heating Oil filter, and reads each `.pkg-price` element inside a `.pkg-card`. Each package is tracked separately.

The workflow runs every six hours. Successful observations are appended to `docs/data.json`; a price reduction updates `docs/notify.txt`. If extraction fails, the job stops without overwriting the existing history.

## Verify the first run

Open **Actions → Monitor Northern Fuels prices → latest run → Fetch and record Heating Oil package prices**. The log should list package descriptions and prices. Compare these with the supplier's Heating Oil view before relying on alerts.

## MacroDroid 6.2.9 Pro

Import `Northern_Fuels_Price_Monitor.macro`, enable it, and allow notifications. The endpoint is:

`https://missatessatessy.github.io/Northern-Fuels-Price-Tracker/notify.txt`

The macro export has not been tested on your phone; check its first execution in MacroDroid's log.

## Files

- `docs/`: dashboard and published data
- `scripts/track.py`: browser-based scraper
- `.github/workflows/monitor.yml`: six-hour workflow
- `Northern_Fuels_Price_Monitor.macro`: MacroDroid import
