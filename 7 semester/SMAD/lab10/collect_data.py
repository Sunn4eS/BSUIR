import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import requests

OUT_CSV = Path(__file__).resolve().parent / "minsk_flats_realt.csv"
RAW_META = Path(__file__).resolve().parent / "data_collection_meta.json"

DISTRICTS = [
    ("Центральный", "centralnyj-rajon"),
    ("Советский", "sovetskij-rajon"),
    ("Первомайский", "pervomajskij-rajon"),
    ("Партизанский", "partizanskij-rajon"),
    ("Заводской", "zavodskoj-rajon"),
    ("Ленинский", "leninskij-rajon"),
    ("Октябрьский", "oktjabrskij-rajon"),
    ("Московский", "moskovskij-rajon"),
    ("Фрунзенский", "frunzenskij-rajon"),
]


def parse_next_data(html: str) -> dict:
    m = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html
    )
    if not m:
        raise ValueError("__NEXT_DATA__ not found")
    return json.loads(m.group(1))["props"]["pageProps"]


def build_shortcut_maps(shortcuts: list) -> dict:
    maps = {}
    for item in shortcuts or []:
        if str(item.get("category")) == "5":
            sc = item.get("shortcuts") or {}
            for key in [
                "houseType",
                "repairState",
                "balconyType",
                "furniture",
                "metroTimeType",
                "toilet",
                "seller",
                "terms",
                "owner",
                "storeyType",
            ]:
                opts = sc.get(key) or []
                maps[key] = {o["value"]: o["label"] for o in opts if "value" in o and "label" in o}
            break
    return maps


def main():
    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})

    # Step 1: Discover current totalCount per district & official category dictionaries
    district_info = []
    shortcut_maps = {}
    for name, slug in DISTRICTS:
        r = sess.get(f"https://realt.by/sale/flats/minsk/{slug}/?page=1", timeout=20)
        r.raise_for_status()
        pp = parse_next_data(r.text)
        if not shortcut_maps:
            shortcut_maps = build_shortcut_maps(pp.get("shortcuts", []))
        tc = int(pp.get("totalCount") or 0)
        objs = pp.get("objects") or []
        district_info.append((name, slug, tc, objs))
        print(f"District {name:14s}: totalCount={tc}")

    total_mkt = sum(tc for _, _, tc, _ in district_info)
    target_total = 700

    # Proportional allocation summing to exactly 700
    raw_targets = [target_total * tc / total_mkt for _, _, tc, _ in district_info]
    targets = [int(math.floor(x)) for x in raw_targets]
    remainder = target_total - sum(targets)
    frac_order = sorted(
        range(len(raw_targets)), key=lambda i: raw_targets[i] - targets[i], reverse=True
    )
    for i in frac_order[:remainder]:
        targets[i] += 1

    # Fetch evenly spaced pages across 1..max_pg (enough pages per district to sample cleanly without VIP-page bias)
    rng = np.random.default_rng(42)
    sampled_records = []
    collection_stats = []

    for (name, slug, tc, p1_objs), tgt in zip(district_info, targets):
        max_pg = max(1, math.ceil(tc / 30))
        # Fetch at least 3 evenly spaced pages (or up to max_pg) for small districts so we aren't restricted to page 1 VIPs
        n_pages = min(max_pg, max(4, math.ceil(tgt / 22)))
        if n_pages == 1:
            pages = [1]
        else:
            # Exclude very last partial page if max_pg > 4 so each page is full, or include across 1..max_pg-1
            upper = max_pg - 1 if max_pg > n_pages else max_pg
            pages = sorted(set(round(1 + i * (upper - 1) / (n_pages - 1)) for i in range(n_pages)))

        pool = []
        seen_uuid = set()
        for pg in pages:
            if pg == 1:
                objs = p1_objs
            else:
                r = sess.get(f"https://realt.by/sale/flats/minsk/{slug}/?page={pg}", timeout=20)
                r.raise_for_status()
                objs = parse_next_data(r.text).get("objects") or []
            for o in objs:
                u = o.get("uuid")
                if u and u not in seen_uuid:
                    seen_uuid.add(u)
                    o["_district"] = name
                    o["_page"] = pg
                    pool.append(o)

        if len(pool) >= tgt:
            idx = rng.choice(len(pool), size=tgt, replace=False)
            chosen = [pool[i] for i in sorted(idx)]
        else:
            chosen = pool

        sampled_records.extend(chosen)
        collection_stats.append({
            "district": name,
            "total_market_listings": tc,
            "market_share_pct": round(tc / total_mkt * 100, 2),
            "pages_fetched": pages,
            "pool_size": len(pool),
            "sampled_rows": len(chosen),
        })
        print(f"  -> {name:14s}: pages={pages}, pool={len(pool):3d}, sampled={len(chosen):3d}")

    # Flatten into tabular dataframe
    rows = []
    for o in sampled_records:
        pr = o.get("priceRates") or {}
        prm2 = o.get("priceRatesPerM2") or {}
        loc = o.get("location") or [None, None]
        rows.append({
            "uuid": o.get("uuid"),
            "code": o.get("code"),
            "created_at": o.get("createdAt"),
            "updated_at": o.get("updatedAt"),
            "district": o.get("_district"),
            "address": o.get("address"),
            "street_name": o.get("streetName"),
            "rooms": o.get("rooms"),
            "area_total": o.get("areaTotal"),
            "area_living": o.get("areaLiving"),
            "area_kitchen": o.get("areaKitchen"),
            "storey": o.get("storey"),
            "storeys": o.get("storeys"),
            "building_year": o.get("buildingYear"),
            "house_type": shortcut_maps.get("houseType", {}).get(o.get("houseType")),
            "repair_state": shortcut_maps.get("repairState", {}).get(o.get("repairState")),
            "balcony_type": shortcut_maps.get("balconyType", {}).get(o.get("balconyType")),
            "furniture": shortcut_maps.get("furniture", {}).get(o.get("furniture")),
            "metro_station": o.get("metroStationName"),
            "metro_line_id": o.get("metroLineId"),
            "metro_time_min": o.get("metroTime"),
            "metro_time_type": shortcut_maps.get("metroTimeType", {}).get(o.get("metroTimeType")),
            "agency_name": o.get("agencyName"),
            "price_usd": pr.get("840"),
            "price_byn": pr.get("933"),
            "price_per_m2_usd": prm2.get("840"),
            "price_change_dir": o.get("priceChangeDirection"),
            "has_video": o.get("hasVideo"),
            "has_3d_tour": o.get("has3dTour"),
            "lon": loc[0] if isinstance(loc, list) and len(loc) >= 2 else None,
            "lat": loc[1] if isinstance(loc, list) and len(loc) >= 2 else None,
        })

    df = pd.DataFrame(rows)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    with open(RAW_META, "w", encoding="utf-8") as f:
        json.dump({
            "source": "Realt.by (https://realt.by/sale/flats/)",
            "total_market_district_tagged": total_mkt,
            "n_rows": len(df),
            "n_cols": df.shape[1],
            "districts": collection_stats,
            "shortcut_maps": shortcut_maps,
        }, f, ensure_ascii=False, indent=2)

    print(f"\nSaved {len(df)} rows x {df.shape[1]} cols to {OUT_CSV}")


if __name__ == "__main__":
    main()
