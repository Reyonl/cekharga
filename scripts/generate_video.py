#!/usr/bin/env python3
"""Generate video scripts (hook, body, CTA, caption) from products.json."""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "products.json"
OUT = ROOT / "output" / "scripts"
OUT.mkdir(parents=True, exist_ok=True)


def load():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def fmt_price(v):
    return "Rp " + f"{int(v):,}".replace(",", ".")


def make_script(p, tpl, idx):
    discount = ""
    if p.get("original_price") and p["original_price"] > p.get("price", 0):
        pct = round((p["original_price"] - p["price"]) / p["original_price"] * 100)
        discount = f"-{pct}%"
    # Harga 0 = tidak ada data -> null, jangan pernah render "Rp 0"
    price = fmt_price(p["price"]) if p.get("price") else None
    orig = fmt_price(p["original_price"]) if p.get("original_price") else None
    # hook/cta kosong -> pakai template (deterministik, urutan katalog)
    hook = p.get("hook") or tpl["hooks"][idx % len(tpl["hooks"])]
    cta = p.get("cta") or tpl["cta"][idx % len(tpl["cta"])]
    if price:
        caption = f"{p['name']} cuma {price}! {discount} {hook} {cta}".strip()
    else:
        caption = f"{p['name']} — cek harga terbaru di link! {hook} {cta}".strip()
    return {
        "id": p["id"],
        "product": p["name"],
        "category": p.get("category", ""),
        "price": price,
        "original_price": orig,
        "discount": discount,
        "rating": p.get("rating"),
        "sold": p.get("sold"),
        "hook": hook,
        "cta": cta,
        "caption": caption,
        "hashtags": " ".join(tpl["hashtags"]),
        "affiliate_url": p["url"],
    }


def main():
    data = load()
    products = data["affiliate"]["links"]
    tpl = data["templates"]
    results = []
    for i, p in enumerate(products):
        s = make_script(p, tpl, i)
        results.append(s)
        (OUT / f"{s['id']}.json").write_text(
            json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    (OUT / "_batch.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Generated {len(results)} scripts -> {OUT}")
    for s in results:
        print(f"  [{s['id']}] {s['hook']} | {s['product']} | {s['price']}")


if __name__ == "__main__":
    main()
