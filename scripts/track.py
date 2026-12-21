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

            # Find the visible Heating Oil text wherever the site places its category control.
            # The previous selector list missed the site's actual clickable element,
            # leaving the default LPG category selected.
            clicked = False
            candidates = page.get_by_text("Heating Oil", exact=True).all()
            for candidate in candidates:
                try:
                    if not candidate.is_visible():
                        continue
                    candidate.click(timeout=5000)
                    clicked = True
                    page.wait_for_timeout(3000)
                    # Confirm the category changed by checking for litre-based cards.
                    units = page.locator("div.variant-group div.packages-row div.pkg-card .pkg-amount span").all_inner_texts()
                    if any(u.strip().lower() in {"l", "litre", "litres", "liter", "liters"} for u in units):
                        break
                except Exception:
                    continue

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
                amount_match = re.search(r"[0-9]+(?:[.,][0-9]+)?", card["amountText"])
                if unit not in {"l", "litre", "litres", "liter", "liters"} or not amount_match:
                    continue
                price_match = PRICE_RE.search(card["priceText"])
                if not price_match:
                    continue
                volume = float(amount_match.group(0).replace(",", "."))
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
