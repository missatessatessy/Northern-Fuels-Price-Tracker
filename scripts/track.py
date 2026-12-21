#!/usr/bin/env python3
"""Fetch Northern Fuels product prices and append a timestamped observation."""
import argparse, json, re, sys, unicodedata
from datetime import datetime, timezone
from pathlib import Path
import requests
from bs4 import BeautifulSoup

URL = "https://northernfuels.im/products"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; NorthernFuelsPriceTracker/1.0)"}
PRICE_RE = re.compile(r"(?:£\s*([0-9]+(?:\.[0-9]{1,2})?)|([0-9]+(?:\.[0-9]{1,2})?)\s*p\b)", re.I)
KEYWORDS = ("heating", "kerosene", "gas oil", "fuel", "oil", "diesel")

def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:90] or "product"

def parse_price(text):
    m = PRICE_RE.search(text)
    if not m: return None
    if m.group(1): return round(float(m.group(1)), 4), "GBP"
    return round(float(m.group(2)) / 100, 4), "GBP"

def is_product_context(text):
    low = text.lower()
    return any(k in low for k in KEYWORDS)

def extract_from_jsonld(soup):
    found = []
    def walk(obj):
        if isinstance(obj, dict):
            typ = obj.get("@type", "")
            if "Product" in (typ if isinstance(typ, list) else [typ]):
                name, offers = obj.get("name"), obj.get("offers", {})
                if isinstance(offers, list): offers = offers[0] if offers else {}
                price = offers.get("price") if isinstance(offers, dict) else None
                currency = offers.get("priceCurrency", "GBP") if isinstance(offers, dict) else "GBP"
                try:
                    if name and price is not None and currency == "GBP": found.append((str(name).strip(), round(float(price), 4), ""))
                except (TypeError, ValueError): pass
            for value in obj.values(): walk(value)
        elif isinstance(obj, list):
            for value in obj: walk(value)
    for tag in soup.select('script[type="application/ld+json"]'):
        try: walk(json.loads(tag.string or tag.get_text()))
        except (json.JSONDecodeError, TypeError): continue
    return found

def extract_products(html):
    soup = BeautifulSoup(html, "html.parser")
    found = extract_from_jsonld(soup)
    selectors = ["article", "[itemtype*='Product']", "[class*='product-card']", "[class*='product-item']", "[class*='product']", "[data-product]", "tr"]
    seen = set()
    for selector in selectors:
        for node in soup.select(selector):
            text = " ".join(node.stripped_strings)
            if not text or len(text) > 2500 or not is_product_context(text): continue
            parsed = parse_price(text)
            if not parsed: continue
            price, _ = parsed
            name = ""
            for candidate in node.select("h1,h2,h3,h4,[class*='title'],[class*='name']"):
                candidate_text = " ".join(candidate.stripped_strings).strip()
                if candidate_text and len(candidate_text) < 140:
                    name = candidate_text
                    break
            if not name:
                lines = [x.strip() for x in node.stripped_strings if x.strip()]
                name = next((x for x in lines if is_product_context(x) and not PRICE_RE.search(x) and len(x) < 140), "")
            if not name: continue
            key = (slug(name), price)
            if key in seen: continue
            seen.add(key)
            found.append((name, price, ""))
    unique = {}
    for name, price, unit in found:
        key = slug(name)
        unique[key] = {"id": key, "name": name, "price": price, "unit": unit}
    return list(unique.values())

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="docs/data.json")
    args = parser.parse_args()
    response = requests.get(URL, headers=HEADERS, timeout=35)
    response.raise_for_status()
    products = extract_products(response.text)
    if not products:
        raise RuntimeError("The page was reachable, but no product prices could be confidently extracted. The website may have changed its layout or may render prices with JavaScript. No history was overwritten.")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"source_url": URL, "current": None, "history": [], "changes": []}
    previous = {p["id"]: p for p in (data.get("current") or {}).get("products", [])}
    history_by_id = {}
    for snap in data.get("history", []):
        for p in snap.get("products", []): history_by_id.setdefault(p["id"], []).append(p["price"])
    changes, enriched, price_drops = data.get("changes", []), [], []
    for product in products:
        old = previous.get(product["id"])
        historic = history_by_id.get(product["id"], [])
        lowest_before = min(historic) if historic else (old.get("lowest_price") if old else None)
        if old:
            product["previous_price"] = old["price"]
            product["change_amount"] = round(product["price"] - old["price"], 4)
            product["change"] = "down" if product["price"] < old["price"] else ("up" if product["price"] > old["price"] else "same")
        else:
            product["previous_price"], product["change_amount"], product["change"] = None, None, "new"
        product["lowest_price"] = min([x for x in [lowest_before, product["price"]] if x is not None])
        product["is_record_low"] = product["price"] < lowest_before if lowest_before is not None else False
        if old and product["price"] < old["price"]:
            price_drops.append({"name": product["name"], "previous_price": old["price"], "price": product["price"]})
        if old and product["price"] != old["price"]:
            changes.append({"checked_at": now, "id": product["id"], "name": product["name"], "previous_price": old["price"], "price": product["price"], "direction": product["change"]})
        enriched.append(product)
    snapshot = {"checked_at": now, "products": enriched}
    data["source_url"], data["current"] = URL, snapshot
    data.setdefault("history", []).append(snapshot)
    data["history"], data["changes"] = data["history"][-2920:], changes[-1000:]
    notify_path = path.parent / "notify.txt"
    if price_drops:
        lines = [f"PRICE DROP | {now}"]
        for drop in price_drops: lines.append(f"{drop['name']}: GBP {drop['previous_price']:.2f} -> GBP {drop['price']:.2f}")
        notify_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif not notify_path.exists(): notify_path.write_text("NO_PRICE_DROP_RECORDED\n", encoding="utf-8")
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Recorded {len(products)} products at {now}")

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print(f"PRICE CHECK FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
