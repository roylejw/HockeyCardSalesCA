"""Store adapters. Each yields raw listings: {title, url, price, regular, in_stock, image}.
Prices are floats in the store's home currency (CAD for Canadian stores, USD for US ones); `regular`
is the store's own "was" price when it shows one."""
import html
import re
import time

import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) HockeyCardSalesBot/1.0 (+https://hockeycardsales.app)"}
DELAY = 1.5  # default seconds between requests to the same store; stores.json can override
MAX_PAGES = 40
# Variant options that sell part of a box, or several boxes, rather than one box (English and French).
NOT_A_BOX_VARIANT = re.compile(
    r"\b(packs?|paquets?|cases?|caisses?|inner|display|demi|half|singles?|bo[iî]tes? \d+|\d+ ?(box|boxes|bo[iî]tes))\b", re.I)


def _fetch(url, params=None):
    for wait in (30, 90, None):
        r = requests.get(url, params=params, headers=HEADERS, timeout=20)
        if r.status_code != 429 or wait is None:
            break
        time.sleep(wait)  # the store asked us to slow down
    r.raise_for_status()
    return r


def _get(url, params):
    return _fetch(url, params).json()


def shopify(store):
    # `country` pins the home currency: some stores convert prices for visitors from elsewhere.
    base = f"https://{store['domain']}"
    seen = set()
    for coll in store.get("collections", ["all"]):
        path = "/products.json" if coll == "all" else f"/collections/{coll}/products.json"
        for page in range(1, MAX_PAGES + 1):
            products = _get(base + path, {"limit": 250, "page": page, "country": store.get("country", "CA")}).get("products", [])
            if not products:
                break
            for p in products:
                img = (p.get("images") or [{}])[0].get("src")
                for v in p.get("variants", []):
                    if NOT_A_BOX_VARIANT.search(v.get("title") or ""):
                        continue  # e.g. a "Pack" or "Inner Case" option on a hobby box listing
                    title = p["title"]
                    if v.get("title") and v["title"] != "Default Title":
                        title = f"{title} - {v['title']}"
                    url = f"{base}/products/{p['handle']}"
                    if len(p.get("variants", [])) > 1:
                        url += f"?variant={v['id']}"
                    if url in seen:
                        continue
                    seen.add(url)
                    price = float(v["price"])
                    cmp = float(v["compare_at_price"]) if v.get("compare_at_price") else None
                    yield {
                        "title": title, "url": url, "price": price,
                        "regular": cmp if cmp and cmp > price else None,
                        "in_stock": bool(v.get("available")), "image": img,
                    }
            time.sleep(store.get("delay", DELAY))


def woocommerce(store):
    base = f"https://{store['domain']}/wp-json/wc/store/v1/products"
    seen = set()
    for term in store.get("search", ["hockey"]):
        for page in range(1, MAX_PAGES + 1):
            products = _get(base, {"search": term, "per_page": 100, "page": page})
            if not products:
                break
            for p in products:
                if p["permalink"] in seen:
                    continue
                seen.add(p["permalink"])
                pr = p.get("prices") or {}
                scale = 10 ** int(pr.get("currency_minor_unit", 2))
                if not pr.get("price"):
                    continue
                price = int(pr["price"]) / scale
                regular = int(pr["regular_price"]) / scale if pr.get("regular_price") else None
                yield {
                    "title": html.unescape(p["name"]), "url": p["permalink"], "price": price,
                    "regular": regular if regular and regular > price else None,
                    "in_stock": bool(p.get("is_in_stock")),
                    "image": (p.get("images") or [{}])[0].get("src"),
                }
            if len(products) < 100:
                break
            time.sleep(store.get("delay", DELAY))


def _text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def _price(fragment):
    """The single dollar amount in an HTML fragment; None if there is none, or a range like $5 - $90."""
    found = re.findall(r"\$\s*([\d,]+(?:\.\d+)?)", _text(fragment))
    return float(found[0].replace(",", "")) if len(found) == 1 else None


def parse_bigcommerce(page):
    """Product cards on a BigCommerce category page."""
    for card in re.findall(r'<article\s+class="card\b.*?</article>', page, re.S):
        link = re.search(r'class="card-title[^"]*"[^>]*>\s*<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', card, re.S)
        now = re.search(r"data-product-price-without-tax\b[^>]*>(.*?)</span>", card, re.S)
        price = _price(now.group(1)) if now else None
        if not link or price is None:
            continue
        was = re.search(r"data-product-non-sale-price-without-tax\b[^>]*>(.*?)</s", card, re.S)
        regular = _price(was.group(1)) if was else None
        image = re.search(r'(?:data-src|src)="(https://cdn\d*\.bigcommerce\.com/[^"]+/products/[^"]+)"', card)
        buttons = _text(card).lower()
        yield {
            "title": _text(link.group(2)), "url": html.unescape(link.group(1)), "price": price,
            "regular": regular if regular and regular > price else None,
            "in_stock": bool(re.search(r"add to cart|choose options|pre-?order now|buy now", buttons))
            and not re.search(r"out of stock|sold out", buttons),
            "image": html.unescape(image.group(1)) if image else None,
        }


def parse_midwest(page):
    """Product cards on a Midwest Cards category page."""
    for card in re.findall(r"<article\b.*?</article>", page, re.S):
        link = re.search(r'<h2[^>]*><a href="(/products/[^"]+)"[^>]*>(.*?)</a></h2>', card, re.S)
        price = re.search(r'_price__\w+"[^>]*>(.*?)</span>', card, re.S)
        stock = re.search(r'_stock__\w+"[^>]*>(.*?)</span>', card, re.S)
        amount = _price(price.group(1)) if price else None
        if link and amount is not None:
            yield {"title": _text(link.group(2)), "url": "https://www.midwestcards.com" + link.group(1), "price": amount,
                   "regular": None, "in_stock": bool(stock) and _text(stock.group(1)).lower() == "in stock", "image": None}


def _category_pages(store, parse):
    """Page through a store's category pages until one has nothing new."""
    seen = set()
    for category in store["categories"]:
        for page in range(1, store.get("max_pages", MAX_PAGES) + 1):
            response = _fetch(f"https://{store['domain']}/{category}", {"page": page} if page > 1 else None)
            new = [item for item in parse(response.text) if item["url"] not in seen]
            seen.update(item["url"] for item in new)
            yield from new
            time.sleep(store.get("delay", DELAY))
            if not new or f"page={page + 1}" not in response.text:
                break
    if not seen:
        raise ValueError("no products found; the page layout may have changed")


def bigcommerce(store):
    return _category_pages(store, parse_bigcommerce)


def midwest(store):
    return _category_pages(store, parse_midwest)


ADAPTERS = {"shopify": shopify, "woocommerce": woocommerce, "bigcommerce": bigcommerce, "midwest": midwest}
