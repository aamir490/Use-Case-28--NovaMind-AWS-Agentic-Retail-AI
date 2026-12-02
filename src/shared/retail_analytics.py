"""Bounded, deterministic read-only retail analytics. No model calls or writes."""
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from boto3.dynamodb.conditions import Key
from shared import keys
from shared.catalog import normalize_alias, validate_sku


CATALOG_LIMIT = 500
RESULT_LIMIT = 20
HISTORY_DAYS = 14
COVER_DAYS = 7


def _bounded(table, condition, maximum):
    rows, cursor = [], None
    while len(rows) < maximum:
        options = dict(KeyConditionExpression=condition, ConsistentRead=True,
                       Limit=min(250, maximum - len(rows)))
        if cursor:
            options["ExclusiveStartKey"] = cursor
        page = table.query(**options)
        rows.extend(page.get("Items", []))
        cursor = page.get("LastEvaluatedKey")
        if not cursor:
            break
    return rows, bool(cursor)


def _prefix(table, shop, prefix, maximum=CATALOG_LIMIT):
    return _bounded(table, Key("pk").eq(keys.shop(shop)["pk"]) & Key("sk").begins_with(prefix), maximum)


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise ValueError("invalid ledger quantity")
    value = Decimal(value)
    if not value.is_finite() or value < 0:
        raise ValueError("invalid ledger quantity")
    return value


def _money(value):
    value = _num(value)
    if value != value.to_integral_value():
        raise ValueError("invalid ledger money")
    return int(value)


def _product(row):
    return {"sku": validate_sku(row["sku"]), "name": row["name"],
            "unit": row["unit"], "category": row.get("category"),
            "unit_price_paise": _money(row["unit_price_paise"]), "currency": "INR"}


def find_products(table, shop, query):
    term = normalize_alias(query)
    rows, incomplete = _prefix(table, shop, "SKU#")
    hits = []
    for row in rows:
        terms = [normalize_alias(x) for x in (row["sku"], row["name"], *row.get("aliases", []))]
        category = row.get("category")
        if category:
            terms.append(normalize_alias(category))
        if any(term in t for t in terms):
            hits.append((0 if term in terms else 1, row["sku"], _product(row)))
    hits.sort(key=lambda x: (x[0], x[1]))
    return {"items": [x[2] for x in hits[:RESULT_LIMIT]],
            "matched_in_examined_catalog": len(hits), "truncated": incomplete or len(hits) > RESULT_LIMIT,
            "catalog_incomplete": incomplete}



def format_inr_paise(amount: int) -> str:
    """Format integer paise as INR without floating-point arithmetic."""
    if type(amount) is not int or amount < 0:
        raise ValueError("invalid INR paise amount")

    whole, fraction = divmod(amount, 100)
    digits = str(whole)

    if len(digits) > 3:
        tail = digits[-3:]
        head = digits[:-3]
        groups = []

        while head:
            groups.insert(0, head[-2:])
            head = head[:-2]

        digits = ",".join(groups + [tail])

    return f"\u20b9{digits}.{fraction:02d}"


def sales_summary(table, shop, start, end, sku=None):
    if not 0 <= (end - start).days <= 30:
        raise ValueError("invalid date range")
    if sku is not None:
        sku = validate_sku(sku)
        if not table.get_item(Key=keys.sku(shop, sku), ConsistentRead=True).get("Item"):
            raise ValueError("unknown SKU")
    days = []
    sold, sales = Decimal(0), 0
    for offset in range((end - start).days + 1):
        day = (start + timedelta(days=offset)).isoformat()
        key = keys.daily_shop_aggregate(shop, day) if sku is None else keys.daily_sku_aggregate(shop, day, sku)
        row = table.get_item(Key=key, ConsistentRead=True).get("Item")
        if row:
            quantity, amount = _num(row.get("sold_quantity", 0)), _money(row.get("sales_paise", 0))
            days.append({
                "date": day,
                "sold_quantity": quantity,
                "sales_paise": amount,
                "sales_display": format_inr_paise(amount),
            })
            sold += quantity
            sales += amount
    return {"days": days, "currency": "INR", "sku": sku, "from_date": start.isoformat(),
            "to_date": end.isoformat(), "calendar_days": (end-start).days+1,
            "recorded_days": len(days), "total_sales_paise": sales,
            "total_sales_display": format_inr_paise(sales),
            "total_sold_quantity": sold,
            "note": "Totals include recorded aggregates only; missing dates do not prove zero sales."}


def reorder_metrics(stock, threshold, sold, history_days=HISTORY_DAYS):
    """Simple replenishment heuristic, not a forecast. Inputs are nonnegative ledger quantities."""
    stock, threshold, sold = map(_num, (stock, threshold, sold))
    if type(history_days) is not int or not 1 <= history_days <= 31:
        raise ValueError("invalid history window")
    daily = sold / history_days
    target = max(threshold, (daily * COVER_DAYS).to_integral_value(rounding=ROUND_CEILING))
    recommended = max(Decimal(0), target-stock).to_integral_value(rounding=ROUND_CEILING)
    return {"quantity": stock, "reorder_level": threshold, "recorded_sold_quantity": sold,
            "average_recorded_daily_units": daily.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP),
            "days_of_cover": (stock/daily).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) if daily else None,
            "suggested_reorder_units": recommended,
            "below_threshold": stock <= threshold}


def reorder_insights(table, shop, end, sku=None):
    start = end - timedelta(days=HISTORY_DAYS-1)
    if sku is not None:
        sku = validate_sku(sku)
        product = table.get_item(Key=keys.sku(shop, sku), ConsistentRead=True).get("Item")
        if not product:
            raise ValueError("unknown SKU")
        products, incomplete = [product], False
    else:
        products, incomplete = _prefix(table, shop, "SKU#", 101)
        # Do not claim whole-shop coverage if the catalog exceeds the supported MVP size.
        if incomplete or len(products) > 100:
            raise ValueError("select a SKU for larger catalogs")
    if sku is not None:
        item = table.get_item(Key=keys.inventory(shop, sku), ConsistentRead=True).get("Item")
        inventory = [item] if item else []
        rows = []
        for offset in range(HISTORY_DAYS):
            day = (start + timedelta(days=offset)).isoformat()
            row = table.get_item(Key=keys.daily_sku_aggregate(shop, day, sku), ConsistentRead=True).get("Item")
            if row:
                rows.append(row)
    else:
        inventory, clipped = _prefix(table, shop, "INV#", CATALOG_LIMIT)
        if clipped:
            raise ValueError("inventory exceeds supported read bound")
        lower = "AGG#DAY#" + start.isoformat()
        upper = "AGG#DAY#" + end.isoformat() + "#\uffff"
        rows, clipped = _bounded(table, Key("pk").eq(keys.shop(shop)["pk"]) & Key("sk").between(lower, upper), 4000)
        if clipped:
            raise ValueError("history exceeds supported read bound")
    stock = {r["sk"].removeprefix("INV#"): r for r in inventory}
    totals, observed = {}, {}
    for r in rows:
        parts = r["sk"].split("#")
        if len(parts) != 5 or parts[3] != "SKU":
            continue
        code = parts[4]
        totals[code] = totals.get(code, Decimal(0)) + _num(r.get("sold_quantity", 0))
        observed[code] = observed.get(code, 0) + 1
    results, missing, no_history = [], 0, 0
    for product in products:
        code = product["sku"]
        if code not in stock or "reorder_level" not in product:
            missing += 1
            continue
        days = observed.get(code, 0)
        if not days:
            no_history += 1
        metrics = reorder_metrics(stock[code]["quantity"], product["reorder_level"], totals.get(code, 0))
        if sku is not None or metrics["below_threshold"] or metrics["suggested_reorder_units"] > 0:
            results.append({**_product(product), **metrics, "recorded_aggregate_days": days})
    results.sort(key=lambda r: (-r["suggested_reorder_units"], r["sku"]))
    return {"items": results[:RESULT_LIMIT], "truncated": len(results) > RESULT_LIMIT,
            "products_examined": len(products), "products_missing_stock_or_threshold": missing,
            "products_without_recorded_history": no_history,
            "recommendation_count": len(results), "from_date": start.isoformat(), "to_date": end.isoformat(),
            "history_days": HISTORY_DAYS, "target_cover_days": COVER_DAYS,
            "note": "Heuristic using current stock and recorded sales over 14 completed calendar days. Missing aggregates count as no recorded demand, not proof of zero demand. No purchase or stock change is performed."}
