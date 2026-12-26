#!/usr/bin/env python3
"""Fetch REAL product images from Shopee product links (Bing image search + provenance validation).

Pipeline:
1. Extract target {shopid, itemid} from each affiliate/product URL (pattern i.{shopid}.{itemid}).
2. Bing image search with exact product title + "shopee" (+ optional brand).
3. For each candidate image:
   - purl  = the page URL the image appeared on (Bing metadata)
   - murl  = direct image URL (Shopee CDN)
   - t     = page title
   Validation (STRICT):
     a. purl contains "i.{shopid}.{itemid}" -> verified=True, method="product_page_exact_match"
     b. else title token overlap >= 0.6 -> verified=False, method="search_title_match" (fallback, DISCLAIMER added)
     c. else -> rejected
4. Download verified image to assets/products/<id>/. Record full provenance in products.json media block.
5. If no verified image: media.status="not_found" (video shows explicit notice; NO generic substitute).

CLI: python scripts/fetch_product_media.py [--limit N]
"""
import json, re, sys, hashlib, html, urllib.parse, urllib.request, subprocess, tempfile
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "products.json"
ASSETS = ROOT / "assets" / "products"
OUTPUT = ROOT / "output" / "scripts"
ASSETS.mkdir(parents=True, exist_ok=True)
OUTPUT.mkdir(parents=True, exist_ok=True)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

TITLE_OVERLAP_THRESHOLD = 0.6


def extract_target_ids(affiliate_url: str):
    """Return (shopid, itemid) from Shopee URL patterns: i.{shop}.{item} or /product/{shop}/{item}."""
    url = affiliate_url or ""
    m = re.search(r"i\.(\d+)\.(\d+)", url)
    if m:
        return m.group(1), m.group(2)
    m2 = re.search(r"/product/(\d+)/(\d+)", url)
    if m2:
        return m2.group(1), m2.group(2)
    return None, None


def bing_image_search(query: str, max_results: int = 10):
    """Bing Images async endpoint (stable, 35+ blocks); returns list of {murl, purl, t}."""
    import urllib.parse as up
    q = up.quote(query)
    url = (f"https://www.bing.com/images/async?q={q}&first=0&count=35"
           f"&relp=35&mmasync=1")
    try:
        resp = subprocess.run(
            ["curl", "-s", "-L", "-A", UA, url],
            capture_output=True, text=True, timeout=45,
        )
        body = resp.stdout
    except Exception as e:
        print(f"  Bing search failed: {e}")
        return []
    blocks = re.findall(r'class="iusc"[^>]*?m="(\{.*?\})"', body, re.DOTALL)
    items = []
    for blk in blocks[:max_results]:
        try:
            d = json.loads(html.unescape(blk))  # unescape &quot; etc.
            items.append({"murl": d.get("murl", ""), "purl": d.get("purl", ""), "t": d.get("t", "")})
        except Exception:
            continue
    return items


def download(url, dest_path: Path) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r, open(dest_path, "wb") as f:
            f.write(r.read())
        return dest_path.exists() and dest_path.stat().st_size > 0
    except Exception as e:
        print(f"  download failed {url}: {e}")
        return False


def token_overlap(a: str, b: str) -> float:
    ta = set(a.lower().split())
    tb = set(b.lower().split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def main():
    limit = 5
    if "--limit" in sys.argv:
        try:
            limit = int(sys.argv[sys.argv.index("--limit") + 1])
        except (ValueError, IndexError):
            pass

    with open(DATA, encoding="utf-8") as f:
        data = json.load(f)
    links = data.get("affiliate", {}).get("links", [])
    if not links:
        print("❌ data/products.json: no affiliate.links")
        return

    processed = 0
    for prod in links[:limit]:
        pid = prod.get("id", "?")
        url = prod.get("url", "")
        name = prod.get("name", "")
        brand = prod.get("brand", "")
        shopid, itemid = extract_target_ids(url)
        print(f"\n=== [{pid}] {name} ===")
        print(f"  URL: {url}")

        media = prod.setdefault("media", {})
        if not shopid or not itemid:
            media.update({"status": "not_found",
                          "note": "Cannot extract shop/item IDs from URL",
                          "method": "extract_ids_failed"})
            print("  ❌ no shop/item IDs")
            continue

        query = f"{name} {brand} shopee".strip()
        cands = bing_image_search(query, max_results=12)
        print(f"  candidates: {len(cands)}")

        verified = None
        for c in cands:
            purl, murl, t = c.get("purl", ""), c.get("murl", ""), c.get("t", "")
            if not murl:
                continue
            exact = f"i.{shopid}.{itemid}" in purl
            ov = token_overlap(name, t)
            if exact:
                verified = {**c, "method": "product_page_exact_match", "overlap": 1.0}
                break
            elif ov >= TITLE_OVERLAP_THRESHOLD and verified is None:
                verified = {**c, "method": "search_title_match", "overlap": ov}
        # keep scanning for exact; only accept search_title_match if no exact found later
        if verified and verified["method"] != "product_page_exact_match":
            for c in cands:
                if f"i.{shopid}.{itemid}" in c.get("purl", ""):
                    verified = {**c, "method": "product_page_exact_match", "overlap": 1.0}
                    break

        if not verified:
            media.update({"status": "not_found",
                          "note": "No verified image found (no exact page match; title overlap below threshold)",
                          "method": "no_verified_candidate",
                          "search_query": query})
            print("  ⚠️ media NOT FOUND (transparent notice will be shown in video)")
            continue

        murl = verified["murl"]
        fname = f"{pid}_{hashlib.md5(murl.encode()).hexdigest()[:10]}.jpg"
        dest = ASSETS / fname
        ok = download(murl, dest)
        if not ok:
            media.update({"status": "not_found",
                          "note": f"Image found ({verified['method']}) but download failed",
                          "method": "download_failed",
                          "image_url": murl})
            print("  ❌ download failed")
            continue

        media.update({
            "status": "verified" if verified["method"] == "product_page_exact_match" else "unverified_fallback",
            "method": verified["method"],
            "title_overlap": round(verified["overlap"], 2),
            "image_url": murl,
            "source_page_url": verified.get("purl", ""),
            "source_page_title": verified.get("t", ""),
            "file_path": str(dest.relative_to(ROOT)),
            "downloaded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "disclaimer": None if verified["method"] == "product_page_exact_match"
                          else "Foto ditemukan lewat pencarian judul produk; BUKAN dari halaman produk target. Gunakan sebagai referensi; konfirmasi manual disarankan.",
        })
        processed += 1
        print(f"  ✅ {media['status']} — method={verified['method']} overlap={media['title_overlap']}")
        print(f"     saved: {dest.relative_to(ROOT)}")

    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "processed": processed,
        "note": "Per-product provenance in data/products.json media blocks.",
    }
    with open(OUTPUT / "fetched_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"\n✅ {processed} products got media. Manifest: {OUTPUT / 'fetched_manifest.json'}")


if __name__ == "__main__":
    main()