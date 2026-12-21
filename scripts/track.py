#!/usr/bin/env python3
"""Track the visible Heating Oil package prices on Northern Fuels."""
import argparse, json, re, sys, unicodedata
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "https://northernfuels.im/products"
PRICE_RE = re.compile(r"£\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)")

def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:90] or "package"

def extract_heating_oil():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-GB", viewport={"width": 1440, "height": 1000})
        try:
            page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)

            # Select the Heating Oil product filter/tab before reading package cards.
            selected = False
            for select in page.locator("select").all():
                options = select.locator("option").all()
                for option in options:
                    label = (option.inner_text() or "").strip().lower()
                    if label == "heating oil":
                        select.select_option(label=option.inner_text().strip())
                        selected = True
                        page.wait_for_timeout(2500)
                        break
                if selected:
                    break

            if not selected:
                candidates = page.locator("button, [role='button'], [role='tab'], a, .variant-group > *")
                for candidate in candidates.all():
                    try:
                        label = " ".join((candidate.inner_text(timeout=1500) or "").split()).lower()
                        if label == "heating oil":
                            candidate.click(timeout=5000)
                            selected = True
                            page.wait_for_timeout(2500)
                            break
                    except Exception:
                        continue

            if not selected:
                # Last resort: click an exact visible text match, but only if it is unique.
                matches = page.get_by_text("Heating Oil", exact=True)
                if matches.count() == 1:
                    matches.first.click(timeout=5000)
                    page.wait_for_timeout(2500)
                    selected = True

            page.wait_for_selector(".pkg-card .pkg-price", timeout=20000)
            cards = page.locator(".pkg-card").evaluate_all("""cards => cards.map((card, index) => {
              const price = card.querySelector('.pkg-price');
              if (!price) return null;
              return {
                index,
                text: (card.innerText || '').replace(/\\s+/g, ' ').trim(),
                priceText: (price.innerText || price.textContent || '').trim()
              };
            }).filter(Boolean)""")

            products = []
            for card in cards:
                match = PRICE_RE.search(card["priceText"])
                if not match:
                    continue
                price = float(match.group(1).replace(",", ""))
                description = card["text"]
                description = PRICE_RE.sub("", description)
                description = " ".join(description.split()).strip(" |·-")
                if not description:
                    description = f"Package {card['index'] + 1}"
                products.append({
                    "id": "heating-oil-" + slug(description),
                    "name": "Heating Oil — " + description,
                    "price": round(price, 2),
                    "unit": "GBP"
                })

            if not products:
                raise RuntimeError("Heating Oil was selected, but no prices were found in .pkg-card .pkg-price.")
            return products
        finally:
            browser.close()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="docs/data.json")
    args = parser.parse_args()

    products = extract_heating_oil()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"source_url": URL, "current": None, "history": [], "changes": []}

    previous = {p["id"]: p for p in (data.get("current") or {}).get("products", [])}
    history_by_id = {}
    for snapshot in data.get("history", []):
        for item in snapshot.get("products", []):
            history_by_id.setdefault(item["id"], []).append(item["price"])

    changes = data.get("changes", [])
    drops = []
    for product in products:
        old = previous.get(product["id"])
        historic = history_by_id.get(product["id"], [])
        lowest_before = min(historic) if historic else (old.get("lowest_price") if old else None)
        if old:
            product["previous_price"] = old["price"]
            product["change_amount"] = round(product["price"] - old["price"], 2)
            product["change"] = "down" if product["price"] < old["price"] else ("up" if product["price"] > old["price"] else "same")
        else:
            product["previous_price"], product["change_amount"], product["change"] = None, None, "new"
        product["lowest_price"] = min([v for v in (lowest_before, product["price"]) if v is not None])
        product["is_record_low"] = lowest_before is not None and product["price"] < lowest_before
        if old and product["price"] < old["price"]:
            drops.append({"name": product["name"], "previous_price": old["price"], "price": product["price"]})
        if old and product["price"] != old["price"]:
            changes.append({"checked_at": now, "id": product["id"], "name": product["name"], "previous_price": old["price"], "price": product["price"], "direction": product["change"]})

    snapshot = {"checked_at": now, "products": products}
    data["source_url"], data["current"] = URL, snapshot
    data.setdefault("history", []).append(snapshot)
    data["history"], data["changes"] = data["history"][-2920:], changes[-1000:]

    notify = path.parent / "notify.txt"
    if drops:
        lines = [f"PRICE DROP | {now}"]
        lines.extend(f"{d['name']}: £{d['previous_price']:.2f} -> £{d['price']:.2f}" for d in drops)
        notify.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif not notify.exists():
        notify.write_text("NO_PRICE_DROP_RECORDED\n", encoding="utf-8")

    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Recorded {len(products)} Heating Oil package prices at {now}")
    for product in products:
        print(f"{product['name']}: £{product['price']:.2f}")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"PRICE CHECK FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
