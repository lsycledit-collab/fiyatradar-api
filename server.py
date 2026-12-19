server_py = '''import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="FiyatRadar AI API")

DATA_FILE = Path(__file__).with_name("offers.json")
CATALOG_FILES = [
    "catalog_merged_180.json",
    "catalog.json",
    "catalog1.json",
    "catalog2.json",
    "catalog3.json",
    "catalog4.json",
]
CACHE_TTL_SECONDS = 60 * 60 * 6

BRAND_DIRECTORY: dict[str, list[str]] = {
    "MARKET": ["BİM", "A101", "ŞOK", "Migros", "CarrefourSA", "Macrocenter", "File Market"],
    "ELEKTRONİK": ["Trendyol", "Hepsiburada", "Amazon TR", "Teknosa", "MediaMarkt", "Vatan Bilgisayar", "İtopya", "N11"],
    "GİYİM": ["LC Waikiki", "Mavi", "Koton", "DeFacto", "Zara", "Mango", "Boyner", "FLO"],
    "KOZMETİK": ["Gratis", "Watsons", "Rossmann", "Sephora"],
    "YEMEK": ["GetirYemek", "Trendyol Yemek", "Yemeksepeti", "Kahve Dünyası", "Starbucks", "Espressolab"],
}

GROUP_META: dict[str, dict[str, Any]] = {
    "water_15l": {"groupTitle": "İçme Suyu (5L / 1.5L)", "category": "MARKET", "emoji": "💧", "variantId": "water_5l", "variantLabel": "5 Litre Pet Su", "avg30Days": 24.0},
    "milk_1l": {"groupTitle": "1 Litre Süt", "category": "MARKET", "emoji": "🥛", "variantId": "sutas_1l", "variantLabel": "Sütaş Tam Yağlı 1L", "avg30Days": 34.5},
    "iphone_16_pro": {"groupTitle": "iPhone 16 Pro", "category": "ELEKTRONİK", "emoji": "📱", "variantId": "ip16p_128", "variantLabel": "128 GB Sıfır", "avg30Days": 76500.0},
    "basic_tee": {"groupTitle": "Basic Pamuklu Tişört", "category": "GİYİM", "emoji": "👕", "variantId": "lcw_tee", "variantLabel": "Standart Kalıp", "avg30Days": 249.0},
    "coffee_filter": {"groupTitle": "Filtre Kahve (Orta Boy)", "category": "YEMEK", "emoji": "☕", "variantId": "local_cafe", "variantLabel": "Yerel Kafe", "avg30Days": 72.0},
}


def _offer(
    group_id: str,
    group_title: str,
    category: str,
    emoji: str,
    variant_id: str,
    variant_label: str,
    avg_30: float,
    store_name: str,
    price: float,
    channel: str = "Mağaza",
    last_checked: str = "ortak liste",
) -> dict[str, Any]:
    return {
        "groupId": group_id,
        "groupTitle": group_title,
        "category": category,
        "emoji": emoji,
        "variantId": variant_id,
        "variantLabel": variant_label,
        "avg30Days": avg_30,
        "storeName": store_name,
        "price": price,
        "channel": channel,
        "lastChecked": last_checked,
        "updatedAt": int(time.time()),
    }


INITIAL_OFFERS: list[dict[str, Any]] = [
    _offer("water_15l", "İçme Suyu (5L / 1.5L)", "MARKET", "💧", "water_5l", "5 Litre Pet Su", 24.0, "BİM", 21.50),
    _offer("water_15l", "İçme Suyu (5L / 1.5L)", "MARKET", "💧", "water_5l", "5 Litre Pet Su", 24.0, "A101", 22.00),
    _offer("water_15l", "İçme Suyu (5L / 1.5L)", "MARKET", "💧", "water_5l", "5 Litre Pet Su", 24.0, "ŞOK", 22.50),
    _offer("water_15l", "İçme Suyu (5L / 1.5L)", "MARKET", "💧", "water_5l", "5 Litre Pet Su", 24.0, "CarrefourSA", 24.90),
    _offer("water_15l", "İçme Suyu (5L / 1.5L)", "MARKET", "💧", "water_5l", "5 Litre Pet Su", 24.0, "Migros", 25.50, "Online & Mağaza"),
    _offer("milk_1l", "1 Litre Süt", "MARKET", "🥛", "sutas_1l", "Sütaş Tam Yağlı 1L", 34.5, "A101", 31.90),
    _offer("milk_1l", "1 Litre Süt", "MARKET", "🥛", "sutas_1l", "Sütaş Tam Yağlı 1L", 34.5, "Migros", 35.95, "Online & Mağaza"),
    _offer("iphone_16_pro", "iPhone 16 Pro", "ELEKTRONİK", "📱", "ip16p_128", "128 GB Sıfır", 76500.0, "Trendyol", 74999.0, "Resmi Satıcı"),
    _offer("basic_tee", "Basic Pamuklu Tişört", "GİYİM", "👕", "lcw_tee", "Standart Kalıp", 249.0, "LC Waikiki", 229.99, "Online & Mağaza"),
    _offer("coffee_filter", "Filtre Kahve (Orta Boy)", "YEMEK", "☕", "local_cafe", "Yerel Kafe", 72.0, "Moda Kahve", 68.0, "1.1 km"),
]


def _catalog_files_to_offers() -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []
    now_ts = int(time.time())
    seen_keys: set[tuple[str, str, str]] = set()
    for fname in CATALOG_FILES:
        path = Path(__file__).with_name(fname)
        if not path.exists():
            continue
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        for g in items:
            if not isinstance(g, dict):
                continue
            gid = str(g.get("id", "")).strip()
            title = str(g.get("groupTitle", "")).strip()
            cat = str(g.get("category", "MARKET")).strip()
            emoji = str(g.get("emoji", "🏷️")).strip()
            for v in g.get("variants") or []:
                if not isinstance(v, dict):
                    continue
                vid = str(v.get("id", f"{gid}_v1"))
                vlabel = str(v.get("label", "Standart"))
                avg = float(v.get("avg30Days") or 0.0)
                for o in v.get("offers") or []:
                    if not isinstance(o, dict):
                        continue
                    price = float(o.get("price") or 0.0)
                    if price <= 0:
                        continue
                    store = str(o.get("storeName", "Mağaza")).strip()
                    dedup_key = (gid, vid, store)
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)
                    converted.append({
                        "groupId": gid,
                        "groupTitle": title,
                        "category": cat,
                        "emoji": emoji,
                        "variantId": vid,
                        "variantLabel": vlabel,
                        "avg30Days": avg,
                        "storeName": store,
                        "price": price,
                        "channel": str(o.get("channel", "Online")),
                        "lastChecked": str(o.get("lastChecked", "catalog")),
                        "updatedAt": now_ts,
                    })
    return converted


def save_offers(offers: list[dict[str, Any]]) -> None:
    DATA_FILE.write_text(json.dumps(offers, ensure_ascii=False, indent=2), encoding="utf-8")


def load_offers() -> list[dict[str, Any]]:
    from_catalogs = _catalog_files_to_offers()
    if from_catalogs:
        return from_catalogs
    if not DATA_FILE.exists():
        save_offers(INITIAL_OFFERS)
        return list(INITIAL_OFFERS)
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list) and data:
            return data
    except Exception:
        pass
    return list(INITIAL_OFFERS)


RAW_OFFERS: list[dict[str, Any]] = load_offers()


class OfferIn(BaseModel):
    groupId: str
    groupTitle: str
    category: str
    emoji: str = "🏷️"
    variantId: str
    variantLabel: str
    avg30Days: float
    storeName: str
    price: float
    channel: str = "Online"
    lastChecked: str = "az önce"


def gemini_verify(offer: dict[str, Any]) -> tuple[bool, str]:
    price = float(offer["price"])
    avg = float(offer["avg30Days"])
    if price <= 0:
        return False, "Fiyat 0 veya negatif"
    if avg > 0 and (price < avg * 0.35 or price > avg * 3.0):
        return False, "30 günlük ortalamadan aşırı sapma"
    return True, "Kural kontrolü geçti"


def gemini_lookup_store_prices(query: str, category: str, stores: list[str]) -> tuple[list[dict[str, Any]], str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return [], "no_api_key"

    prompt = (
        f"Türkiye'de '{query}' ({category}) için şu firmalardaki en güncel TL fiyatlarını ara: "
        f"{', '.join(stores)}. "
        'Sadece JSON dizi döndür: [{"storeName":"BİM","price":21.5,"channel":"Mağaza"}]. '
        "Fiyatını bulamadığın firmayı ekleme."
    )
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
    }).encode("utf-8")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={urllib.parse.quote(api_key)}"
    )
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=18) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            parts = payload.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            text = "\\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
            start, end = text.find("["), text.rfind("]")
            if start == -1 or end == -1:
                return [], "parse_error"
            parsed = json.loads(text[start : end + 1])
            out: list[dict[str, Any]] = []
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                price = float(item.get("price") or 0)
                if price <= 0:
                    continue
                out.append({
                    "storeName": str(item.get("storeName", "Mağaza")).strip(),
                    "price": price,
                    "channel": str(item.get("channel", "Mağaza")).strip(),
                    "lastChecked": "Gemini Canlı",
                    "isVerified": True,
                })
            return (out, "gemini_search") if out else ([], "empty_result")
    except Exception as exc:
        return [], f"error:{type(exc).__name__}"


def build_catalog(offers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in offers:
        if float(row.get("price") or 0) <= 0:
            continue
        gid = row["groupId"]
        g = groups.setdefault(
            gid,
            {
                "id": gid,
                "groupTitle": row["groupTitle"],
                "category": row["category"],
                "emoji": row["emoji"],
                "variants": {},
            },
        )
        vid = row["variantId"]
        v = g["variants"].setdefault(
            vid,
            {
                "id": vid,
                "label": row["variantLabel"],
                "avg30Days": row["avg30Days"],
                "offers": [],
            },
        )
        v["offers"].append({
            "storeName": row["storeName"],
            "price": row["price"],
            "channel": row["channel"],
            "lastChecked": row["lastChecked"],
            "isVerified": True,
        })

    catalog = []
    for g in groups.values():
        variants = []
        for v in g["variants"].values():
            v["offers"] = sorted(v["offers"], key=lambda o: o["price"])
            variants.append(v)
        g["variants"] = variants
        catalog.append(g)
    return catalog


@app.get("/")
def root() -> dict[str, str]:
    return {"status": "ok", "service": "FiyatRadar AI API"}


@app.get("/catalog")
def get_catalog() -> list[dict[str, Any]]:
    return build_catalog(RAW_OFFERS)


@app.get("/debug/stats")
def debug_stats() -> dict[str, Any]:
    existing = [f for f in CATALOG_FILES if Path(__file__).with_name(f).exists()]
    catalog = build_catalog(RAW_OFFERS)
    return {
        "existing_catalog_files": existing,
        "raw_offers_count": len(RAW_OFFERS),
        "groups_count": len(catalog),
    }


@app.get("/brands")
def get_brands(category: str | None = None) -> dict[str, list[str]]:
    if category:
        key = category.upper()
        return {key: BRAND_DIRECTORY.get(key, [])}
    return BRAND_DIRECTORY


@app.get("/catalog/{group_id}/live-prices")
def get_live_prices(group_id: str, force: bool = False) -> dict[str, Any]:
    matching = [r for r in RAW_OFFERS if r["groupId"] == group_id]
    meta = GROUP_META.get(group_id)

    if matching:
        base = matching[0]
        category = base["category"]
        query = f"{base['groupTitle']} {base['variantLabel']}"
    elif meta:
        base = {
            "groupId": group_id,
            "groupTitle": meta["groupTitle"],
            "category": meta["category"],
            "emoji": meta["emoji"],
            "variantId": meta["variantId"],
            "variantLabel": meta["variantLabel"],
            "avg30Days": meta["avg30Days"],
        }
        category = meta["category"]
        query = f"{meta['groupTitle']} {meta['variantLabel']}"
    else:
        return {"groupId": group_id, "source": "not_found", "offers": []}

    stores = BRAND_DIRECTORY.get(category, ["BİM", "A101", "ŞOK", "Migros", "CarrefourSA"])
    newest_ts = max((int(r.get("updatedAt") or 0) for r in matching), default=0)
    is_fresh = (time.time() - newest_ts) < CACHE_TTL_SECONDS

    source = "cache"
    if force or not matching or not is_fresh:
        ai_rows, status = gemini_lookup_store_prices(query, category, stores)
        if ai_rows:
            source = "gemini_search"
            now_ts = int(time.time())
            kept = [r for r in RAW_OFFERS if not (r["groupId"] == group_id and r.get("lastChecked") == "Gemini Canlı")]
            for r in ai_rows:
                kept.append({
                    **base,
                    "storeName": r["storeName"],
                    "price": r["price"],
                    "channel": r["channel"],
                    "lastChecked": r["lastChecked"],
                    "updatedAt": now_ts,
                })
            RAW_OFFERS[:] = kept
            save_offers(RAW_OFFERS)
            matching = [r for r in RAW_OFFERS if r["groupId"] == group_id]
        else:
            source = f"cache_fallback({status})"

    by_store: dict[str, dict[str, Any]] = {}
    for r in matching:
        store = r["storeName"]
        prev = by_store.get(store)
        if prev is None or float(r["price"]) < float(prev["price"]):
            by_store[store] = {
                "storeName": store,
                "price": float(r["price"]),
                "channel": r.get("channel", "Mağaza"),
                "lastChecked": r.get("lastChecked", "ortak liste"),
                "isVerified": True,
            }

    return {"groupId": group_id, "source": source, "offers": sorted(by_store.values(), key=lambda o: o["price"])}


@app.post("/offers")
def add_offer(offer: OfferIn) -> dict[str, Any]:
    row = offer.model_dump()
    row["updatedAt"] = int(time.time())
    ok, reason = gemini_verify(row)
    if not ok:
        return {"accepted": False, "reason": reason}
    RAW_OFFERS.append(row)
    save_offers(RAW_OFFERS)
    return {"accepted": True, "reason": f"{reason} (kaydedildi)"}
'''

with open("server.py", "w", encoding="utf-8") as f:
    f.write(server_py.lstrip())

print("Saved server.py successfully")
