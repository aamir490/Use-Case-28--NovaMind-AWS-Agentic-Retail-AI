#!/usr/bin/env python3
"""Offline reproducible demo export; no boto3 or network operations."""
import argparse
from collections import defaultdict, Counter
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import random
import sys
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from shared import keys
from shared.catalog import CatalogProduct, ShopCatalog

SHOPS = (("demo-nashik", "NovaMind Demo Nashik", "Nashik"),
         ("demo-pune", "NovaMind Demo Pune", "Pune"),
         ("demo-mumbai", "NovaMind Demo Mumbai", "Mumbai"))
# Pack descriptions are part of the unique product name; all quantities are packs/items.
CATEGORIES = {
    "Staples": "Rice 1 kg|Wheat flour 1 kg|Sugar 1 kg|Salt 1 kg|Poha 500 g|Rava 500 g|Besan 500 g|Maida 500 g|Oats 500 g|Bajra flour 1 kg",
    "Pulses": "Toor dal 500 g|Moong dal 500 g|Masoor dal 500 g|Urad dal 500 g|Chana dal 500 g|Rajma 500 g|Kabuli chana 500 g|Kala chana 500 g|Whole moong 500 g|Matki 500 g",
    "Dairy": "Toned milk 500 ml|Full cream milk 500 ml|Curd 400 g|Paneer 200 g|Butter 100 g|Ghee 500 ml|Cheese slices 200 g|Buttermilk 200 ml|Lassi 200 ml|Milk powder 200 g",
    "Snacks": "Plain khakhra 200 g|Masala sev 200 g|Chivda 200 g|Potato chips 50 g|Banana chips 100 g|Roasted chana 200 g|Peanuts 200 g|Papad 200 g|Popcorn 100 g|Cream biscuits 100 g",
    "Beverages": "Tea 250 g|Coffee 50 g|Lemon drink 200 ml|Mango drink 200 ml|Orange juice 1 L|Coconut water 200 ml|Mineral water 1 L|Soda water 750 ml|Rose syrup 500 ml|Chocolate drink mix 200 g",
    "Cooking oils": "Sunflower oil 1 L|Groundnut oil 1 L|Mustard oil 1 L|Soybean oil 1 L|Rice bran oil 1 L|Sesame oil 500 ml|Coconut cooking oil 500 ml|Olive oil 250 ml|Corn oil 1 L|Safflower oil 1 L",
    "Spices": "Turmeric 100 g|Red chilli powder 100 g|Coriander powder 100 g|Cumin 100 g|Garam masala 50 g|Mustard seeds 100 g|Black pepper 50 g|Fenugreek seeds 100 g|Hing 25 g|Cinnamon 50 g",
    "Personal care": "Bath soap 100 g|Toothpaste 100 g|Toothbrush single|Shampoo 180 ml|Hair oil 100 ml|Face wash 100 ml|Hand wash 250 ml|Talc 100 g|Body lotion 100 ml|Shaving cream 70 g",
    "Home care": "Detergent powder 1 kg|Dishwash bar 200 g|Floor cleaner 500 ml|Toilet cleaner 500 ml|Glass cleaner 500 ml|Scrub pad single|Garbage bags 15 pack|Laundry soap 200 g|Tissue roll single|Room freshener 100 ml",
    "Bakery": "White bread 400 g|Brown bread 400 g|Pav 6 pack|Rusk 200 g|Marie biscuits 200 g|Jeera biscuits 200 g|Plain cake 100 g|Multigrain bread 400 g|Khari 200 g|Fruit bun 2 pack",
}
DAYS = 90
SALES = 5000


def generate(end_date: date, seed: int = 2026):
    rng = random.Random(seed)
    start = end_date - timedelta(days=DAYS - 1)
    tz = ZoneInfo("Asia/Kolkata")
    def stamp(day, minute):
        return datetime.combine(day, time(0), tzinfo=tz).__add__(timedelta(minutes=minute)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    rows = []
    aggregates = {}
    stock = {}
    last = {}
    prices = {}
    products = {}
    seq = 0
    def movement(shop, sku, day, minute, kind, qty):
        nonlocal seq
        seq += 1
        at = stamp(day, minute)
        cid = str(uuid5(NAMESPACE_URL, f"novamind-demo-v1:{seed}:{end_date}:{shop}:{seq}"))
        delta = -qty if kind == "SALE" else qty
        amount = qty * prices[(shop, sku)][kind]
        stock[(shop, sku)] += delta
        assert stock[(shop, sku)] >= 0
        last[(shop, sku)] = at
        rows.append({**keys.movement(shop, at, cid, sku), "command_id": cid, "sku": sku, "kind": kind,
                     "quantity": qty, "delta": delta, "occurred_at": at, "local_day": day.isoformat(),
                     "currency": "INR", "amount_paise": amount, "source": "synthetic_demo"})
        for key in (keys.daily_sku_aggregate(shop, day.isoformat(), sku), keys.daily_shop_aggregate(shop, day.isoformat())):
            a = aggregates.setdefault((key["pk"], key["sk"]), {**key, "movement_count": 0, "sold_quantity": 0,
                                      "sales_paise": 0, "restocked_quantity": 0, "restock_cost_paise": 0})
            a["movement_count"] += 1
            a["sold_quantity" if kind == "SALE" else "restocked_quantity"] += qty
            a["sales_paise" if kind == "SALE" else "restock_cost_paise"] += amount
            a["updated_at"] = at
    for shop, name, city in SHOPS:
        rows.append({**keys.shop(shop), "shop_id": shop, "name": name, "city": city, "currency": "INR",
                     "timezone": "Asia/Kolkata", "created_at": stamp(start, 0), "source": "synthetic_demo"})
        catalog = []
        for ci, (category, names) in enumerate(CATEGORIES.items(), 1):
            for pi, name in enumerate(names.split("|"), 1):
                sku = f"SKU-{ci:02d}-{pi:02d}"
                price = rng.randrange(20, 351) * 100
                cost = price * rng.randrange(65, 86) // 100
                product = CatalogProduct(shop, sku, name, "pack", (), Decimal(rng.randrange(5, 16)), cost, price)
                catalog.append(product)
                item = product.item()
                item.update(category=category, demo_gst_rate_bps=(0, 500, 1200, 1800)[(ci - 1) % 4], source="synthetic_demo")
                item["reorder_level"] = int(product.reorder_level)
                rows.append(item)
                prices[(shop, sku)] = {"SALE": price, "RESTOCK": cost}
                stock[(shop, sku)] = 0
                movement(shop, sku, start, 0, "RESTOCK", rng.randrange(10, 36))
        catalog = ShopCatalog(shop, tuple(catalog))
        rows.extend(catalog.alias_items())
        products[shop] = [p.sku for p in catalog.products]
    # Exact count spread across the whole inclusive window; chronological processing.
    for day_idx in range(DAYS):
        day = start + timedelta(days=day_idx)
        count = SALES // DAYS + (day_idx < SALES % DAYS)
        for i in range(count):
            shop = SHOPS[(day_idx + i) % len(SHOPS)][0]
            sku = rng.choice(products[shop]); qty = rng.randint(1, 5)
            minute = 480 + i * 10
            if stock[(shop, sku)] < qty:
                movement(shop, sku, day, minute - 1, "RESTOCK", rng.randrange(15, 41))
            movement(shop, sku, day, minute, "SALE", qty)
    for (shop, sku), quantity in sorted(stock.items()):
        rows.append({**keys.inventory(shop, sku), "quantity": quantity, "updated_at": last[(shop, sku)]})
    rows.extend(aggregates.values())
    return sorted(rows, key=lambda r: (r["pk"], r["sk"]))


def export(output: Path, end_date: date, seed: int):
    rows = generate(end_date, seed)
    output.mkdir(parents=True, exist_ok=False)
    data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for r in rows).encode("utf-8")
    (output / "items.jsonl").write_bytes(data)
    shops = {}
    for shop, _, _ in SHOPS:
        partition = [r for r in rows if r["pk"] == "SHOP#" + shop]
        sales = [r for r in partition if r.get("kind") == "SALE"]
        shops[shop] = {"products": sum(r["sk"].startswith("SKU#") for r in partition),
                       "sales": len(sales), "sales_paise": sum(r["amount_paise"] for r in sales),
                       "inventory_units": sum(r["quantity"] for r in partition if r["sk"].startswith("INV#"))}
    manifest = {"schema": "novamind-demo-v1", "seed": seed, "start_date": str(end_date - timedelta(days=DAYS - 1)),
                "end_date": str(end_date), "days": DAYS, "currency": "INR", "items": len(rows),
                "sales": SALES, "sha256": hashlib.sha256(data).hexdigest(), "shops": shops}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--end-date", type=date.fromisoformat, required=True)
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--output", type=Path, default=ROOT / "_audit/data/retail-demo")
    a = p.parse_args()
    print(json.dumps(export(a.output, a.end_date, a.seed), indent=2))
