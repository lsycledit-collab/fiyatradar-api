import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
CATALOG_FILE = BASE_DIR / "catalog.json"
OFFERS_FILE = BASE_DIR / "offers.json"

CATEGORIES: list[tuple[str, str, list[str]]] = [
    ("MARKET", "🛒", ["BİM", "A101", "ŞOK", "Migros", "CarrefourSA", "File Market"]),
    ("ELEKTRONİK", "📱", ["Trendyol", "Hepsiburada", "Amazon TR", "Teknosa", "MediaMarkt", "N11"]),
    ("GİYİM", "👕", ["LC Waikiki", "Mavi", "Koton", "DeFacto", "Boyner", "FLO"]),
    ("KOZMETİK", "✨", ["Gratis", "Watsons", "Rossmann", "Sephora"]),
    ("YEMEK", "🍽️", ["GetirYemek", "Trendyol Yemek", "Yemeksepeti", "Kahve Dünyası", "Starbucks"]),
]


def call_gemini_json(prompt: str, api_key: str) -> list[dict[str, Any]]:
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
    }).encode("utf-8")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={urllib.parse.quote(api_key)}"
    )
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    parts = (
        payload.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [])
    )
    text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1:
        return []
    parsed = json.loads(text[start : end + 1])
    return parsed if isinstance(parsed, list) else []


def load_existing_catalog() -> list[dict[str, Any]]:
    if not CATALOG_FILE.exists():
        return []
    try:
        data = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def merge_catalog(existing: list[dict[str, Any]], incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for g in existing:
        if isinstance(g, dict) and g.get("id"):
            by_id[str(g["id"]).strip()] = g

    for raw in incoming:
        if not isinstance(raw, dict):
            continue
        gid = str(raw.get("id") or "").strip()
        title = str(raw.get("groupTitle") or "").strip()
        if not gid or not title:
            continue

        cat = str(raw.get("category") or "MARKET").strip().upper()
        emoji = str(raw.get("emoji") or "🏷️").strip()
        variants_in = raw.get("variants") or []
        norm_variants: list[dict[str, Any]] = []

        for v_idx, v in enumerate(variants_in):
            if not isinstance(v, dict):
                continue
            vid = str(v.get("id") or f"{gid}_v{v_idx + 1}").strip()
            label = str(v.get("label") or "Standart").strip()
            offers_map: dict[str, dict[str, Any]] = {}
            for o in v.get("offers") or []:
                if not isinstance(o, dict):
                    continue
                price = float(o.get("price") or 0.0)
                if price <= 0:
                    continue
                store = str(o.get("storeName") or "Mağaza").strip()
                offer_obj = {
                    "storeName": store,
                    "price": round(price, 2),
                    "channel": str(o.get("channel") or "Online").strip(),
                    "lastChecked": str(o.get("lastChecked") or "Gemini Otomatik").strip(),
                    "isVerified": True,
                }
                prev = offers_map.get(store)
                if prev is None or offer_obj["price"] < prev["price"]:
                    offers_map[store] = offer_obj

            if offers_map:
                prices = [x["price"] for x in offers_map.values()]
                avg_30 = float(v.get("avg30Days") or 0.0)
                if avg_30 <= 0:
                    avg_30 = round(sum(prices) / len(prices), 2)
                norm_variants.append({
                    "id": vid,
                    "label": label,
                    "avg30Days": avg_30,
                    "offers": sorted(offers_map.values(), key=lambda x: x["price"]),
                })

        if not norm_variants:
            continue

        new_group = {
            "id": gid,
            "groupTitle": title,
            "category": cat,
            "emoji": emoji,
            "variants": norm_variants,
        }

        if gid not in by_id:
            by_id[gid] = new_group
        else:
            existing_vars = {
                str(v.get("id")): v
                for v in by_id[gid].get("variants", [])
                if isinstance(v, dict) and v.get("id")
            }
            for nv in norm_variants:
                vid = nv["id"]
                if vid not in existing_vars:
                    existing_vars[vid] = nv
                else:
                    omap = {
                        str(o.get("storeName")): o
                        for o in existing_vars[vid].get("offers", [])
                        if isinstance(o, dict) and o.get("storeName")
                    }
                    for no in nv["offers"]:
                        omap[no["storeName"]] = no
                    existing_vars[vid]["offers"] = sorted(omap.values(), key=lambda x: float(x["price"]))
            by_id[gid]["variants"] = list(existing_vars.values())

    return list(by_id.values())


def sync_offers_cache(catalog: list[dict[str, Any]]) -> None:
    now_ts = int(time.time())
    rows: list[dict[str, Any]] = []
    for g in catalog:
        gid = g["id"]
        title = g["groupTitle"]
        cat = g["category"]
        emoji = g["emoji"]
        for v in g.get("variants", []):
            for o in v.get("offers", []):
                rows.append({
                    "groupId": gid,
                    "groupTitle": title,
                    "category": cat,
                    "emoji": emoji,
                    "variantId": v["id"],
                    "variantLabel": v["label"],
                    "avg30Days": v["avg30Days"],
                    "storeName": o["storeName"],
                    "price": o["price"],
                    "channel": o["channel"],
                    "lastChecked": o["lastChecked"],
                    "updatedAt": now_ts,
                })
    OFFERS_FILE.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("GEMINI_API_KEY ortam degiskeni eksik.")

    per_category = int(os.getenv("ITEMS_PER_CATEGORY", "25"))
    catalog = load_existing_catalog()

    for category, emoji, stores in CATEGORIES:
        existing_ids = [
            g.get("id") for g in catalog
            if isinstance(g, dict) and str(g.get("category", "")).upper() == category
        ]
        prompt = (
            f"Türkiye için {category} kategorisinde {per_category} adet popüler ürün ve güncel TL fiyatları üret. "
            f"Mağazalar: {', '.join(stores)}. "
            f"Şu id'lerle çakışma: {', '.join(str(x) for x in existing_ids[-40:])}. "
            "Sadece geçerli JSON dizi döndür. Şema:\n"
            '[{"id":"mkt_ornek_1","groupTitle":"Ürün Adı","category":"' + category + '","emoji":"' + emoji + '",'
            '"variants":[{"id":"mkt_ornek_1_v1","label":"Varyant","avg30Days":100.0,'
            '"offers":[{"storeName":"BİM","price":95.0,"channel":"Mağaza","lastChecked":"Gemini Otomatik"}]}]}]'
        )
        try:
            incoming = call_gemini_json(prompt, api_key)
            catalog = merge_catalog(catalog, incoming)
            print(f"{category}: +{len(incoming)} ham kayit islendi (toplam grup: {len(catalog)})")
        except Exception as exc:
            print(f"{category}: hata -> {type(exc).__name__}: {exc}")
        time.sleep(1.5)

    CATALOG_FILE.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    sync_offers_cache(catalog)
    print(f"Tamamlandi. catalog.json grup sayisi: {len(catalog)}")


if __name__ == "__main__":
    main()
