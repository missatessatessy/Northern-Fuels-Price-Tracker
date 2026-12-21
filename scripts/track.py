#!/usr/bin/env python3
"""Track Northern Fuels Heating Oil prices, identified by litre-based packages."""
import argparse, json, re, sys
from datetime import datetime, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = "https://northernfuels.im/products"
PRICE_RE = re.compile(r"£\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)")
# Heating oil package cards are litre-based; bottled gas cards are kg-based.
LITRE_RE = re.compile(r"(?<![a-z0-9])([0-9]+(?:\.[0-9]+)?)\s*(?:l|litres?|liters?)\b", re.I)
KG_RE = re.compile(r"(?<![a-z0-9])([0-9]+(?:\.[0-9]+)?)\s*kg\b", re.I)

def extract_heating_oil():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-GB", viewport={"width": 1440, "height": 1000})
        try:
            page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)

            # Select the site's actual Home Heating Fuel tab. The visible label is
            # not "Heating Oil"; that mismatch left the Gas Bottles tab selected.
            tabs = page.locator("div.product-tabs button.product-tab")
            heating_index = tabs.evaluate_all("""tabs => tabs.findIndex(tab =>
              (tab.querySelector('.tab-name')?.textContent || '').trim() === 'Home Heating Fuel'
            )""")
            if heating_index < 0:
                raise RuntimeError("Could not find the Home Heating Fuel category tab.")

            heating_tab = tabs.nth(heating_index)
            if "active" not in (heating_tab.get_attribute("class") or "").split():
                heating_tab.click(timeout=10000)

            # Verify both the selected category and its litre-based package cards
            # before reading prices. Never fall back to the Gas Bottles category.
            page.wait_for_function("""() => {
              const activeTab = document.querySelector(
                'div.product-tabs button.product-tab.active .tab-name'
              );
              if ((activeTab?.textContent || '').trim() !== 'Home Heating Fuel') return false;
              const units = [...document.querySelectorAll(
                'div.variant-group div.packages-row div.pkg-card .pkg-amount span'
              )].map(el => (el.textContent || '').trim().toLowerCase());
              return units.some(unit => ['l', 'litre', 'litres', 'liter', 'liters'].includes(unit));
            }""", timeout=30000)
            page.wait_for_timeout(1000)

            # Read package cards from the exact structure identified by the user.
            page.wait_for_selector("div.variant-group div.packages-row div.pkg-card div.pkg-price", timeout=20000)
            cards = page.locator("div.variant-group div.packages-row div.pkg-card").evaluate_all("""cards => cards.map((card, index) => {
              const amount = card.querySelector('.pkg-amount');
              const amountText = (amount?.innerText || amount?.textContent || '').replace(/\\s+/g, ' ').trim();
              const unitText = (amount?.querySelector('span')?.innerText || amount?.querySelector('span')?.textContent || '').trim();
              const priceText = (card.querySelector('.pkg-price')?.innerText || card.querySelector('.pkg-price')?.textContent || '').trim();
              return {
                index,
                amountText,
                unitText,
                priceText,
                text: (card.innerText || '').replace(/\\s+/g, ' ').trim()
              };
            })""")

            products = []
            for card in cards:
                # The site's actual markup puts the volume in .pkg-amount
                # and its unit in a nested span (e.g. 74<span>L</span>).
                # Read those separately; do not infer volume from the full card text.
                unit = card["unitText"].strip().lower()
                amount_match = re.search(r"[0-9][0-9.,]*", card["amountText"])
                if unit not in {"l", "litre", "litres", "liter", "liters"} or not amount_match:
                    continue
                price_match = PRICE_RE.search(card["priceText"])
                if not price_match:
                    continue
                # Commas in package volumes are thousands separators (e.g. 1,000 L),
                # not decimal points. Dots remain available for fractional volumes.
                volume_text = amount_match.group(0).replace(",", "")
                volume = float(volume_text)
                price = float(price_match.group(1).replace(",", ""))
                volume_label = f"{volume:g} L"
                products.append({
                    "id": f"heating-oil-{volume:g}l",
                    "name": f"Heating Oil — {volume_label}",
                    "price": round(price, 2),
                    "unit": volume_label,
                    "volume_litres": volume
                })

            # No silent fallback to whichever category happens to be selected.
            if not products:
                card_summary = " | ".join(c["text"][:180] for c in cards[:8])
                raise RuntimeError(
                    "No litre-based package cards were found. Refusing to record possible gas bottles. "
                    "Check the Heating Oil filter and card text. Visible cards: " + card_summary
                )

            # Avoid duplicate cards for the same package volume.
            deduped = {}
            for product in products:
                deduped[product["id"]] = product
            return sorted(deduped.values(), key=lambda p: p["volume_litres"])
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

    # Only compare with prior litre-based Heating Oil entries. Earlier scraper
    # runs mistakenly recorded kg-based bottled gas and are intentionally ignored.
    previous = {
        p["id"]: p for p in (data.get("current") or {}).get("products", [])
        if p.get("volume_litres") is not None or re.search(r"\b[0-9.]+\s*L\b", p.get("unit", ""), re.I)
    }
    history_by_id = {}
    for snapshot in data.get("history", []):
        for item in snapshot.get("products", []):
            if item.get("volume_litres") is not None:
                history_by_id.setdefault(item["id"], []).append(item["price"])

    changes = [c for c in data.get("changes", []) if c.get("id") in previous]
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
    data["history"] = [s for s in data.get("history", []) if any(p.get("volume_litres") is not None for p in s.get("products", []))]
    data["history"].append(snapshot)
    data["history"], data["changes"] = data["history"][-2920:], changes[-1000:]

    notify = path.parent / "notify.txt"
    if drops:
        lines = [f"PRICE DROP | {now}"]
        lines.extend(f"{d['name']}: £{d['previous_price']:.2f} -> £{d['price']:.2f}" for d in drops)
        notify.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif not notify.exists():
        notify.write_text("NO_PRICE_DROP_RECORDED\n", encoding="utf-8")

    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Recorded {len(products)} litre-based Heating Oil packages at {now}")
    for product in products:
        print(f"{product['name']}: £{product['price']:.2f}")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"PRICE CHECK FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
