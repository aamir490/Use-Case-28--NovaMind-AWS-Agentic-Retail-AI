"""Tools Lambda: the shop's stock and sales, exposed to the agent as MCP tools through AgentCore Gateway (Part 4).

The Gateway calls this function with the tool arguments as the event and the tool name in the client context
("<target>___<tool>"). shop_id, message_id and at are NOT chosen by the model: the agent's code overwrites them with
the values of the WhatsApp message being handled, so a message can only ever touch its own shop.
Every write is exactly once per (message, kind, product): a retried message never counts twice.
"""
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

from shared import keys

log = logging.getLogger()
log.setLevel(logging.INFO)
SHOP_TZ = timezone(timedelta(hours=1))           # Casablanca (UTC+1 outside Ramadan)
_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def product_name(p: str) -> str:
    return re.sub(r"\s+", " ", str(p).strip().lower())[:60]


def number(x) -> Decimal:
    q = Decimal(str(x))
    if not q.is_finite() or q < 0 or q > 100000:
        raise ValueError(f"bad quantity {x!r}")
    return q


def shop_day(at: str) -> str:
    t = datetime.fromisoformat(at.replace("Z", "+00:00")) if at else datetime.now(timezone.utc)
    return t.astimezone(SHOP_TZ).strftime("%Y-%m-%d")


def _write(args: dict, kind: str, product: str, qty: Decimal) -> dict:
    """Event + stock change in one transaction; the event's condition makes a retry a no-op."""
    shop, wamid, day = args["shop_id"], args["message_id"], shop_day(args.get("at", ""))
    evt = {**keys.event(shop, day, wamid, kind, product), "kind": kind, "product": product, "quantity": qty,
           "message_id": wamid, "at": args.get("at", "")}
    stock_key = keys.stock(shop, product)
    if kind == "count":
        change = {"Put": {"TableName": table().name, "Item": {**stock_key, "product": product, "qty": qty, "updated_at": args.get("at", "")}}}
    else:
        change = {"Update": {"TableName": table().name, "Key": stock_key,
                             "UpdateExpression": "ADD qty :d SET product = :p, updated_at = :t",
                             "ExpressionAttributeValues": {":d": qty if kind == "restock" else -qty, ":p": product,
                                                           ":t": args.get("at", "")}}}
    client = table().meta.client
    try:
        client.transact_write_items(TransactItems=[
            {"Put": {"TableName": table().name, "Item": evt, "ConditionExpression": "attribute_not_exists(pk)"}}, change])
        status = "recorded"
    except client.exceptions.TransactionCanceledException as e:
        if any(r.get("Code") == "ConditionalCheckFailed" for r in e.response.get("CancellationReasons", [])):
            status = "already recorded"          # same message handled before: never count twice
        else:
            raise
    return {"product": product, "quantity": float(qty), "status": status, "stock": current(shop, product)}


def current(shop: str, product: str):
    item = table().get_item(Key=keys.stock(shop, product)).get("Item")
    return float(item["qty"]) if item else None


def items_of(args: dict) -> list[tuple[str, Decimal]]:
    items = args.get("items") or []
    if not isinstance(items, list) or not items or len(items) > 20:
        raise ValueError("items must be a list of 1 to 20 {product, quantity}")
    return [(product_name(i["product"]), number(i["quantity"])) for i in items]


def record_sale(args):
    return {"sold": [_write(args, "sale", p, q) for p, q in items_of(args)]}


def record_restock(args):
    return {"received": [_write(args, "restock", p, q) for p, q in items_of(args)]}


def set_stock(args):
    return {"counted": [_write(args, "count", product_name(args["product"]), number(args["quantity"]))]}


def get_stock(args):
    shop = args["shop_id"]
    wanted = {product_name(p) for p in (args.get("products") or [])}
    rows = table().query(KeyConditionExpression=Key("pk").eq(f"SHOP#{shop}") & Key("sk").begins_with("STOCK#"))["Items"]
    stock = {r["product"]: float(r["qty"]) for r in rows if not wanted or r["product"] in wanted}
    return {"stock": stock, "unknown": sorted(wanted - set(stock))}


def sales_today(args):
    shop, day = args["shop_id"], shop_day(args.get("at", ""))
    rows = table().query(KeyConditionExpression=Key("pk").eq(f"SHOP#{shop}") & Key("sk").begins_with(f"EVT#{day}#"))["Items"]
    sold: dict[str, float] = {}
    for r in rows:
        if r["kind"] == "sale":
            sold[r["product"]] = sold.get(r["product"], 0) + float(r["quantity"])
    return {"day": day, "sold": sold}


TOOLS = {f.__name__: f for f in (record_sale, record_restock, set_stock, get_stock, sales_today)}


def handler(event, context):
    custom = getattr(getattr(context, "client_context", None), "custom", None) or {}
    name = custom.get("bedrockAgentCoreToolName", event.get("tool", "")).split("___")[-1]
    args = event if isinstance(event, dict) else {}
    if name not in TOOLS:
        return {"error": f"unknown tool {name!r}"}
    if not re.fullmatch(r"[a-z0-9-]{1,40}", str(args.get("shop_id", ""))) or not args.get("message_id"):
        return {"error": "shop_id and message_id are set by the system"}
    if not table().get_item(Key=keys.shop(args["shop_id"])).get("Item"):
        return {"error": "unknown shop"}
    try:
        out = TOOLS[name](args)
    except (ValueError, KeyError, TypeError) as e:
        return {"error": str(e)}
    log.info("%s shop=%s msg=%s", name, args["shop_id"], args["message_id"])
    return out
