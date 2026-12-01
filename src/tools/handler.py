"""Tools Lambda: the shop's stock and sales, exposed to the agent as MCP tools through AgentCore Gateway (Part 4).

The Gateway calls this function with the tool arguments as the event and the tool name in the client context
("<target>___<tool>"). shop_id, message_id and at are NOT chosen by the model: the agent's code overwrites them with
the values of the WhatsApp message being handled, so a message can only ever touch its own shop.
Every write is exactly once per (message, kind, product): a retried message never counts twice.
"""
import json
import hmac
import logging
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import boto3
from boto3.dynamodb.conditions import Key

from shared import keys
from shared.auth import AuthorizationDenied, authorize_shop
from shared.catalog import CatalogContractError, validate_paise, validate_shop_id
from shared.mutations import normalize_mutation, proposal_hash

log = logging.getLogger()
log.setLevel(logging.INFO)
DEFAULT_SHOP_TIMEZONE = "Asia/Kolkata"
LEGACY_SHOP_TZ = timezone(timedelta(hours=1))    # Casablanca (UTC+1 outside Ramadan)
MAX_MOVEMENT_LINES = 25
MAX_TRANSACTION_ACTIONS = 100
MAX_TRANSACTION_BYTES = 4 * 1024 * 1024
_table = None


class InventoryTransactionError(ValueError):
    pass


class InsufficientStockError(InventoryTransactionError):
    pass


class IdempotencyConflictError(InventoryTransactionError):
    pass


class StaleLeaseError(InventoryTransactionError):
    pass


class ConfirmationRequiredError(InventoryTransactionError):
    pass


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


def query_all(**kwargs) -> list[dict]:
    """Read every DynamoDB result page; dashboard and tool reads must not truncate."""
    items: list[dict] = []
    while True:
        page = table().query(**kwargs)
        items.extend(page.get("Items", []))
        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            return items
        kwargs = {**kwargs, "ExclusiveStartKey": last_key}


def shop_timezone(shop: str):
    """Resolve explicit IANA metadata, retaining the legacy fixed-offset fallback."""
    metadata = table().get_item(Key=keys.shop(shop)).get("Item")
    if not metadata:
        raise ValueError("unknown shop")
    timezone_name = metadata.get("timezone")
    if timezone_name is None:
        if metadata.get("currency") != "INR":
            return LEGACY_SHOP_TZ
        timezone_name = DEFAULT_SHOP_TIMEZONE
    if not isinstance(timezone_name, str):
        raise ValueError("invalid shop timezone")
    try:
        return ZoneInfo(timezone_name)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("invalid shop timezone") from None


def shop_day(shop: str, at: str) -> str:
    t = datetime.fromisoformat(at.replace("Z", "+00:00")) if at else datetime.now(timezone.utc)
    return t.astimezone(shop_timezone(shop)).strftime("%Y-%m-%d")


def _command_id(value: object) -> str:
    if not isinstance(value, str) or len(value) != 36:
        raise InventoryTransactionError("command_id must be a 36-character UUID")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError):
        raise InventoryTransactionError("command_id must be a 36-character UUID") from None
    if str(parsed) != value:
        raise InventoryTransactionError("command_id must be a canonical UUID")
    return value


def _paise_from_ddb(value: object) -> int:
    """Convert DynamoDB's integral Decimal representation without rounding."""
    if isinstance(value, Decimal):
        if not value.is_finite() or value != value.to_integral_value():
            raise CatalogContractError("amount must be an integral number of paise")
        value = int(value)
    return validate_paise(value)


def _occurred_at(value: object) -> str:
    if not isinstance(value, str) or not value:
        raise InventoryTransactionError("occurred_at is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise InventoryTransactionError("invalid occurred_at") from None
    if parsed.tzinfo is None:
        raise InventoryTransactionError("occurred_at must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_movement_lines(kind: object, lines: object) -> tuple[str, tuple[dict, ...]]:
    """Canonicalize write lines before confirmation/hash comparison or a transaction."""
    try:
        return normalize_mutation(kind, lines)
    except ValueError as error:
        raise InventoryTransactionError(str(error)) from None


def _catalog_for_lines(shop: str, lines: tuple[dict, ...]) -> dict[str, dict]:
    catalog: dict[str, dict] = {}
    for line in lines:
        item = table().get_item(Key=keys.sku(shop, line["sku"])).get("Item")
        if not item or item.get("sku") != line["sku"] or item.get("currency") != "INR":
            raise InventoryTransactionError(f"unknown SKU {line['sku']}")
        try:
            catalog[line["sku"]] = {"unit_price_paise": _paise_from_ddb(item["unit_price_paise"]),
                                    "unit_cost_paise": _paise_from_ddb(item["unit_cost_paise"])}
        except (CatalogContractError, KeyError) as error:
            raise InventoryTransactionError(f"invalid catalog record for {line['sku']}") from error
    return catalog


def _integer_paise(unit_paise: int, quantity: Decimal) -> Decimal:
    amount = Decimal(unit_paise) * quantity
    if amount != amount.to_integral_value():
        raise InventoryTransactionError("quantity does not produce an integer paise amount")
    return amount


def _aggregate_action(key: dict, kind: str, quantity: Decimal, delta: Decimal, amount: Decimal | None, at: str) -> dict:
    values = {":one": Decimal(1), ":at": at}
    additions = ["movement_count :one"]
    if kind == "SALE":
        values.update({":quantity": quantity, ":amount": amount})
        additions.extend(["sold_quantity :quantity", "sales_paise :amount"])
    elif kind == "RESTOCK":
        values.update({":quantity": quantity, ":amount": amount})
        additions.extend(["restocked_quantity :quantity", "restock_cost_paise :amount"])
    else:
        values[":delta"] = delta
        additions.append("count_adjustment_delta :delta")
    return {"Update": {"TableName": table().name, "Key": key,
                       "UpdateExpression": f"ADD {', '.join(additions)} SET updated_at = :at",
                       "ExpressionAttributeValues": values}}


def _inventory_action(shop: str, sku: str, kind: str, quantity: Decimal, expected: Decimal, at: str) -> tuple[dict, Decimal]:
    key = keys.inventory(shop, sku)
    if kind == "SALE":
        return ({"Update": {"TableName": table().name, "Key": key,
                            "UpdateExpression": "ADD quantity :delta SET updated_at = :at",
                            "ConditionExpression": "attribute_exists(quantity) AND quantity >= :required",
                            "ExpressionAttributeValues": {":delta": -quantity, ":required": quantity, ":at": at}}}, -quantity)
    if kind == "RESTOCK":
        return ({"Update": {"TableName": table().name, "Key": key,
                            "UpdateExpression": "ADD quantity :delta SET updated_at = :at",
                            "ExpressionAttributeValues": {":delta": quantity, ":at": at}}}, quantity)
    return ({"Update": {"TableName": table().name, "Key": key,
                        "UpdateExpression": "SET quantity = :quantity, updated_at = :at",
                        "ConditionExpression": "attribute_not_exists(quantity) OR quantity = :expected",
                        "ExpressionAttributeValues": {":quantity": quantity, ":expected": expected, ":at": at}}}, quantity - expected)


def _json_safe(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def apply_inventory_movement(args: dict) -> dict:
    """Commit one normalized multi-SKU movement; intentionally not registered as an MCP tool yet."""
    if not isinstance(args, dict):
        raise InventoryTransactionError("movement must be an object")
    try:
        shop = validate_shop_id(args["shop_id"])
    except (CatalogContractError, KeyError) as error:
        raise InventoryTransactionError("invalid shop_id") from error
    command_id = _command_id(args.get("command_id"))
    kind, lines = normalize_movement_lines(args.get("kind"), args.get("lines"))
    command_key = keys.command(shop, command_id)
    existing = table().get_item(Key=command_key, ConsistentRead=True).get("Item")
    lease_epoch = args.get("lease_epoch")
    if isinstance(lease_epoch, bool) or not isinstance(lease_epoch, int) or lease_epoch < 1:
        raise InventoryTransactionError("lease_epoch must be a positive integer")
    if not existing:
        raise StaleLeaseError("command lease does not exist")
    preview = {"kind": kind, "lines": list(lines)}
    expected_proposal_hash = proposal_hash(shop_id=shop, actor_sub=existing.get("actor_sub"), command_id=command_id,
                                           proposal=preview, expires_at=existing.get("confirmation_expires_at"))
    if existing.get("proposal") != preview or existing.get("proposal_hash") != expected_proposal_hash or \
            existing.get("confirmed_proposal_hash") != expected_proposal_hash:
        raise ConfirmationRequiredError("confirmed proposal does not match movement")
    membership = authorize_shop(table(), existing.get("actor_sub"), shop, "inventory.write")
    if existing.get("status") in {"COMPLETED", "FAILED"} and existing.get("result") is not None:
        return {**existing["result"], "idempotent": True}
    if existing.get("status") != "PROCESSING":
        raise ConfirmationRequiredError("command is not confirmed for execution")

    at = _occurred_at(args.get("occurred_at"))
    lease_checked_at = (_occurred_at(args.get("lease_checked_at")) if args.get("lease_checked_at") else
                        datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    day = shop_day(shop, at)
    catalog = _catalog_for_lines(shop, lines)
    transactions: list[dict] = []
    result_lines: list[dict] = []
    for line in lines:
        sku, quantity = line["sku"], line["quantity"]
        inventory = table().get_item(Key=keys.inventory(shop, sku)).get("Item") or {}
        expected = inventory.get("quantity", Decimal(0))
        action, delta = _inventory_action(shop, sku, kind, quantity, expected, at)
        amount = (_integer_paise(catalog[sku]["unit_price_paise"], quantity) if kind == "SALE" else
                  _integer_paise(catalog[sku]["unit_cost_paise"], quantity) if kind == "RESTOCK" else None)
        movement = {**keys.movement(shop, at, command_id, sku), "command_id": command_id, "sku": sku,
                    "kind": kind, "quantity": quantity, "delta": delta, "occurred_at": at, "local_day": day,
                    "currency": "INR", "amount_paise": amount}
        transactions.extend([
            {"Put": {"TableName": table().name, "Item": movement, "ConditionExpression": "attribute_not_exists(sk)"}},
            action,
            _aggregate_action(keys.daily_sku_aggregate(shop, day, sku), kind, quantity, delta, amount, at),
        ])
        result_lines.append({"sku": sku, "quantity": quantity, "delta": delta})
    transactions.append(_aggregate_action(keys.daily_shop_aggregate(shop, day), kind,
                                          sum((line["quantity"] for line in lines), Decimal(0)),
                                          sum((line["delta"] for line in result_lines), Decimal(0)),
                                          sum((_integer_paise(catalog[line["sku"]]["unit_price_paise" if kind == "SALE" else "unit_cost_paise"], line["quantity"])
                                               for line in lines), Decimal(0)) if kind != "COUNT_ADJUSTMENT" else None, at))
    result = {"command_id": command_id, "kind": kind, "day": day, "lines": result_lines}
    transactions.append({"ConditionCheck": {
        "TableName": table().name, "Key": keys.membership(membership.actor_sub, shop),
        "ConditionExpression": "#state=:active AND #role IN (:owner,:editor)",
        "ExpressionAttributeNames": {"#state": "state", "#role": "role"},
        "ExpressionAttributeValues": {":active": "ACTIVE", ":owner": "owner", ":editor": "editor"}}})
    transactions.append({"Update": {"TableName": table().name, "Key": command_key,
                                     "UpdateExpression": "SET #status=:completed, #result=:result, completed_at=:at REMOVE GSI1PK, GSI1SK, execution_token",
                                     "ConditionExpression": ("#status=:processing AND lease_epoch=:epoch AND lease_expires_at>=:now "
                                                             "AND proposal_hash=:hash AND confirmed_proposal_hash=:hash"),
                                     "ExpressionAttributeNames": {"#status": "status", "#result": "result"},
                                     "ExpressionAttributeValues": {":completed": "COMPLETED", ":processing": "PROCESSING",
                                                                    ":result": result, ":at": at, ":epoch": lease_epoch,
                                                                    ":now": lease_checked_at, ":hash": expected_proposal_hash}}})
    if len(transactions) > MAX_TRANSACTION_ACTIONS:
        raise InventoryTransactionError("transaction action limit exceeded")
    if len(json.dumps(_json_safe(transactions), separators=(",", ":")).encode()) > MAX_TRANSACTION_BYTES:
        raise InventoryTransactionError("transaction payload limit exceeded")
    # Use the server clock as close to the transaction as possible; explicit
    # lease_checked_at is retained only for the local primitive's clock tests.
    if not args.get("lease_checked_at"):
        lease_checked_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        transactions[-1]["Update"]["ExpressionAttributeValues"][":now"] = lease_checked_at
    client = table().meta.client
    try:
        client.transact_write_items(TransactItems=transactions)
    except client.exceptions.TransactionCanceledException as error:
        existing = table().get_item(Key=command_key, ConsistentRead=True).get("Item")
        if existing and existing.get("status") in {"COMPLETED", "FAILED"} and existing.get("result") is not None:
            return {**existing["result"], "idempotent": True}
        if not existing or existing.get("status") != "PROCESSING" or existing.get("lease_epoch") != lease_epoch or \
                existing.get("lease_expires_at", "") < lease_checked_at:
            raise StaleLeaseError("stale or expired lease") from error
        authorize_shop(table(), existing.get("actor_sub"), shop, "inventory.write")
        if kind == "SALE":
            raise InsufficientStockError("insufficient stock") from error
        raise InventoryTransactionError("inventory transaction rejected") from error
    return {**result, "idempotent": False}


def _write(args: dict, kind: str, product: str, qty: Decimal) -> dict:
    """Event + stock change in one transaction; the event's condition makes a retry a no-op."""
    shop, wamid = args["shop_id"], args["message_id"]
    day = shop_day(shop, args.get("at", ""))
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
    rows = query_all(KeyConditionExpression=Key("pk").eq(f"SHOP#{shop}") & Key("sk").begins_with("STOCK#"))
    stock = {r["product"]: float(r["qty"]) for r in rows if not wanted or r["product"] in wanted}
    return {"stock": stock, "unknown": sorted(wanted - set(stock))}


def sales_today(args):
    shop, day = args["shop_id"], shop_day(args["shop_id"], args.get("at", ""))
    rows = query_all(KeyConditionExpression=Key("pk").eq(f"SHOP#{shop}") & Key("sk").begins_with(f"EVT#{day}#"))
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


def _retail_context(args):
    """Independently verify the live, server-issued command lease before any MCP read."""
    shop = validate_shop_id(args.get("shop_id"))
    command_id = _command_id(args.get("command_id"))
    token = args.get("execution_token")
    epoch = args.get("lease_epoch")
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        raise AuthorizationDenied("invalid execution context")
    if not isinstance(epoch, str) or not re.fullmatch(r"[1-9][0-9]{0,18}", epoch):
        raise AuthorizationDenied("invalid execution context")
    command = table().get_item(Key=keys.command(shop, command_id), ConsistentRead=True).get("Item")
    if not command or command.get("status") != "PROCESSING" or command.get("lease_epoch") != int(epoch):
        raise AuthorizationDenied("invalid execution context")
    stored = command.get("execution_token")
    if not isinstance(stored, str) or not hmac.compare_digest(stored, token):
        raise AuthorizationDenied("invalid execution context")
    if datetime.fromisoformat(command["lease_expires_at"].replace("Z", "+00:00")) <= datetime.now(timezone.utc):
        raise AuthorizationDenied("expired execution context")
    if command.get("request", {}).get("kind") != "QUESTION":
        raise AuthorizationDenied("read command required")
    authorize_shop(table(), command.get("actor_sub"), shop, "inventory.read")
    return shop


def retail_handler(event, context):
    """Deployed MCP boundary: read-only tools, never legacy WhatsApp mutations."""
    try:
        custom = getattr(getattr(context, "client_context", None), "custom", None) or {}
        name = custom.get("bedrockAgentCoreToolName", "").split("___")[-1]
        if name not in {"get_inventory", "get_sales_summary"} or not isinstance(event, dict):
            return {"error": "unsupported tool"}
        shop = _retail_context(event)
        if name == "get_inventory":
            sku = event.get("sku")
            if sku:
                from shared.catalog import validate_sku
                sku = validate_sku(sku)
                item = table().get_item(Key=keys.inventory(shop, sku), ConsistentRead=True).get("Item")
                return _json_safe({"items": [{"sku": sku, "quantity": item["quantity"]}] if item else [],
                                   "truncated": False})
            page = table().query(KeyConditionExpression=Key("pk").eq(f"SHOP#{shop}") & Key("sk").begins_with("INV#"),
                                 Limit=100, ConsistentRead=True)
            return _json_safe({"items": [{"sku": x["sk"].removeprefix("INV#"), "quantity": x["quantity"]}
                                        for x in page.get("Items", [])], "truncated": bool(page.get("LastEvaluatedKey"))})
        start, end = date.fromisoformat(event["from_date"]), date.fromisoformat(event["to_date"])
        if not 0 <= (end - start).days <= 30:
            return {"error": "invalid date range (maximum 31 days)"}
        days = []
        for offset in range((end - start).days + 1):
            day = (start + timedelta(days=offset)).isoformat()
            item = table().get_item(Key=keys.daily_shop_aggregate(shop, day), ConsistentRead=True).get("Item")
            if item:
                days.append({"date": day, "sold_quantity": item.get("sold_quantity", 0),
                             "sales_paise": item.get("sales_paise", 0)})
        return _json_safe({"days": days, "currency": "INR"})
    except (AuthorizationDenied, ValueError, KeyError, TypeError):
        return {"error": "request denied or invalid"}
