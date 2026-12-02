"""HTTP API handlers. Identity is accepted only from API Gateway's JWT authorizer."""
import base64
import json
import os
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from commands import handler as commands
from shared import keys
from shared.auth import AuthorizationDenied, authorize_shop
from shared.catalog import CatalogContractError, validate_shop_id, validate_sku

MAX_BODY_BYTES = 8_192
MAX_PAGE_SIZE = 100
MAX_SALES_DAYS = 31
MAX_CATEGORY_AGGREGATES = 5_000
MAX_CATEGORY_PRODUCTS = 500
_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def _json_default(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    raise TypeError


def _response(status: int, body: dict) -> dict:
    return {"statusCode": status, "headers": {"content-type": "application/json"},
            "body": json.dumps(body, default=_json_default, separators=(",", ":"))}


def _error(status: int, message: str) -> dict:
    return _response(status, {"message": message})


def _claims(event: dict) -> str:
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    if not isinstance(claims, dict) or claims.get("token_use") != "access":
        raise AuthorizationDenied("access token required")
    actor_sub = claims.get("sub")
    if not isinstance(actor_sub, str):
        raise AuthorizationDenied("access token required")
    return actor_sub


def _shop_id(event: dict) -> str:
    try:
        return validate_shop_id(event.get("pathParameters", {}).get("shop_id"))
    except CatalogContractError:
        raise ValueError("invalid shop") from None


def _query(event: dict, name: str) -> str | None:
    value = event.get("queryStringParameters") or {}
    value = value.get(name)
    return value if isinstance(value, str) else None


def _page_size(event: dict) -> int:
    value = _query(event, "limit")
    if value is None:
        return 50
    if not value.isdecimal() or not 1 <= int(value) <= MAX_PAGE_SIZE:
        raise ValueError("invalid limit")
    return int(value)


def _decode_cursor(cursor: str | None, shop_id: str) -> dict | None:
    if cursor is None:
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        key = json.loads(base64.urlsafe_b64decode(padded.encode()).decode())
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("invalid cursor") from None
    if not isinstance(key, dict) or key.get("pk") != f"SHOP#{shop_id}" or not isinstance(key.get("sk"), str):
        raise ValueError("invalid cursor")
    return {"pk": key["pk"], "sk": key["sk"]}


def _encode_cursor(key: dict | None) -> str | None:
    if not key:
        return None
    return base64.urlsafe_b64encode(json.dumps({"pk": key["pk"], "sk": key["sk"]}, separators=(",", ":")).encode()).decode().rstrip("=")


def _body(event: dict) -> dict:
    body = event.get("body")
    if not isinstance(body, str) or len(body.encode()) > MAX_BODY_BYTES:
        raise ValueError("invalid request body")
    try:
        value = json.loads(body)
    except json.JSONDecodeError:
        raise ValueError("invalid JSON") from None
    if not isinstance(value, dict):
        raise ValueError("request body must be an object")
    return value


def _validate_command(body: dict) -> dict:
    if set(body) != {"request"} or not isinstance(body["request"], dict):
        raise ValueError("request must contain only request")
    request = body["request"]
    kind = request.get("kind")
    if kind not in {"SALE", "RESTOCK", "COUNT_ADJUSTMENT"} or set(request) != {"kind", "lines"}:
        raise ValueError("invalid command request")
    lines = request.get("lines")
    if not isinstance(lines, list) or not 1 <= len(lines) <= 25:
        raise ValueError("invalid command lines")
    normalized = []
    for line in lines:
        if not isinstance(line, dict) or set(line) != {"sku", "quantity"}:
            raise ValueError("invalid command line")
        try:
            sku = validate_sku(line["sku"])
        except CatalogContractError:
            raise ValueError("invalid command line") from None
        quantity = line["quantity"]
        if isinstance(quantity, bool) or not isinstance(quantity, (int, str)):
            raise ValueError("invalid command line")
        normalized.append({"sku": sku, "quantity": quantity})
    return {"kind": kind, "lines": normalized}


def _proposal_hash(body: dict) -> str:
    if set(body) != {"proposal_hash"} or not isinstance(body["proposal_hash"], str):
        raise ValueError("confirmation must contain only proposal_hash")
    return body["proposal_hash"]


def _idempotency_key(event: dict) -> str:
    headers = event.get("headers") or {}
    value = next((item for name, item in headers.items() if name.lower() == "idempotency-key"), None)
    if not isinstance(value, str):
        raise ValueError("Idempotency-Key is required")
    return value


def _command_id(event: dict) -> str:
    value = event.get("pathParameters", {}).get("command_id")
    try:
        if not isinstance(value, str) or str(UUID(value)) != value:
            raise ValueError
    except ValueError:
        raise ValueError("invalid command") from None
    return value


def _list_shops(actor_sub: str) -> dict:
    items = []
    page = table().query(KeyConditionExpression=Key("pk").eq(f"USER#{actor_sub}") & Key("sk").begins_with("SHOP#"))
    while True:
        for item in page.get("Items", []):
            shop_id = item["sk"].removeprefix("SHOP#")
            if item.get("state") == "ACTIVE":
                membership = authorize_shop(table(), actor_sub, shop_id, "shops.read")
                items.append({"shop_id": membership.shop_id, "role": membership.role})
        if not page.get("LastEvaluatedKey"):
            return {"shops": items}
        page = table().query(KeyConditionExpression=Key("pk").eq(f"USER#{actor_sub}") & Key("sk").begins_with("SHOP#"),
                             ExclusiveStartKey=page["LastEvaluatedKey"])


def _inventory(actor_sub: str, shop_id: str, event: dict) -> dict:
    authorize_shop(table(), actor_sub, shop_id, "inventory.read")

    pk = f"SHOP#{shop_id}"
    args = {
        "KeyConditionExpression": Key("pk").eq(pk) &
        Key("sk").begins_with("INV#"),
        "Limit": _page_size(event)
    }

    cursor = _decode_cursor(_query(event, "cursor"), shop_id)
    if cursor:
        args["ExclusiveStartKey"] = cursor

    page = table().query(**args)
    inventory = page.get("Items", [])

    skus = {
        item["sk"].removeprefix("INV#")
        for item in inventory
    }

    catalog_by_sku = {}

    if skus:
        catalog_args = {
            "KeyConditionExpression": Key("pk").eq(pk) &
            Key("sk").between(
                "SKU#" + min(skus),
                "SKU#" + max(skus)
            )
        }

        while True:
            catalog_page = table().query(**catalog_args)

            for product in catalog_page.get("Items", []):
                sku = product["sk"].removeprefix("SKU#")
                if sku in skus:
                    catalog_by_sku[sku] = product

            if not catalog_page.get("LastEvaluatedKey"):
                break

            catalog_args["ExclusiveStartKey"] = catalog_page["LastEvaluatedKey"]

    items = []

    for item in inventory:
        sku = item["sk"].removeprefix("INV#")
        product = catalog_by_sku.get(sku, {})

        row = {
            "sku": sku,
            "quantity": item.get("quantity", Decimal(0))
        }

        for field in ("name", "category", "unit", "reorder_level"):
            if product.get(field) is not None:
                row[field] = product[field]

        items.append(row)

    authorize_shop(table(), actor_sub, shop_id, "inventory.read")

    return {
        "items": items,
        "next_cursor": _encode_cursor(page.get("LastEvaluatedKey"))
    }


def _sales_summary(actor_sub: str, shop_id: str, event: dict) -> dict:
    authorize_shop(table(), actor_sub, shop_id, "inventory.read")
    try:
        start, end = date.fromisoformat(_query(event, "from") or ""), date.fromisoformat(_query(event, "to") or "")
    except ValueError:
        raise ValueError("from and to must be ISO dates") from None
    if end < start or (end - start).days > MAX_SALES_DAYS:
        raise ValueError("invalid sales date range")

    def valid_paise(value):
        return (not isinstance(value, bool) and isinstance(value, (int, Decimal)) and
                Decimal(value).is_finite() and Decimal(value) >= 0 and
                Decimal(value) == Decimal(value).to_integral_value())

    # Primary daily totals are bounded by the validated date window, never by the
    # optional category-detail row limit.
    days, valid_day_totals, invalid_daily_revenue = [], [], 0
    calendar_days = (end - start).days + 1
    for offset in range(calendar_days):
        day = (start + timedelta(days=offset)).isoformat()
        item = table().get_item(Key=keys.daily_shop_aggregate(shop_id, day), ConsistentRead=True).get("Item")
        if not item:
            continue
        revenue = item.get("sales_paise", Decimal(0))
        days.append({"date": day, "sold_quantity": item.get("sold_quantity", Decimal(0)),
                     "sales_paise": revenue})
        if valid_paise(revenue):
            valid_day_totals.append(Decimal(revenue))
        else:
            invalid_daily_revenue += 1

    # Category detail is best-effort and bounded independently. Querying one day
    # at a time makes the fully covered portion explicit when the limit is hit.
    rows, aggregates_incomplete, aggregate_days_scanned = [], False, 0
    category_through_date = None
    for offset in range(calendar_days):
        day = (start + timedelta(days=offset)).isoformat()
        category_query = {
            "KeyConditionExpression": Key("pk").eq(f"SHOP#{shop_id}") &
                                      Key("sk").begins_with(f"AGG#DAY#{day}#SKU#"),
            "ConsistentRead": True,
        }
        while True:
            remaining = MAX_CATEGORY_AGGREGATES - len(rows)
            if remaining <= 0:
                aggregates_incomplete = True
                break
            category_query["Limit"] = min(1_000, remaining)
            page = table().query(**category_query)
            rows.extend(page.get("Items", []))
            if not page.get("LastEvaluatedKey"):
                aggregate_days_scanned += 1
                category_through_date = day
                break
            if len(rows) >= MAX_CATEGORY_AGGREGATES:
                aggregates_incomplete = True
                break
            category_query["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        if aggregates_incomplete:
            break

    sku_sales, invalid_records = {}, 0
    for item in rows:
        suffix = item["sk"].removeprefix("AGG#DAY#")
        day, marker, sku = suffix.partition("#SKU#")
        amount = item.get("sales_paise", Decimal(0))
        if len(day) != 10 or marker != "#SKU#" or not sku or not valid_paise(amount):
            invalid_records += 1
            continue
        sku_sales[sku] = sku_sales.get(sku, Decimal(0)) + Decimal(amount)

    catalog, catalog_incomplete = {}, False
    if sku_sales:
        catalog_query = {
            "KeyConditionExpression": Key("pk").eq(f"SHOP#{shop_id}") & Key("sk").begins_with("SKU#"),
            "ConsistentRead": True,
        }
        examined = 0
        while examined < MAX_CATEGORY_PRODUCTS:
            catalog_query["Limit"] = min(100, MAX_CATEGORY_PRODUCTS - examined)
            page = table().query(**catalog_query)
            products = page.get("Items", [])
            examined += len(products)
            for product in products:
                catalog[product["sk"].removeprefix("SKU#")] = product
            if not page.get("LastEvaluatedKey"):
                break
            if examined >= MAX_CATEGORY_PRODUCTS:
                catalog_incomplete = True
                break
            catalog_query["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    categories, unmapped, uncategorized = {}, 0, 0
    for sku, amount in sku_sales.items():
        product = catalog.get(sku)
        category = product.get("category") if product else None
        if not product:
            category, unmapped = "Unmapped products", unmapped + 1
        elif not isinstance(category, str) or not category.strip():
            category, uncategorized = "Uncategorized", uncategorized + 1
        else:
            category = category.strip()
        categories[category] = categories.get(category, Decimal(0)) + amount

    recorded_total = sum(valid_day_totals, Decimal(0))
    component_total = sum(categories.values(), Decimal(0))
    complete = not (aggregates_incomplete or catalog_incomplete or invalid_records or
                    invalid_daily_revenue or unmapped or uncategorized)
    notes = []
    if component_total <= recorded_total:
        difference = recorded_total - component_total
        if difference:
            categories["Unattributed sales"] = categories.get("Unattributed sales", Decimal(0)) + difference
            complete = False
            notes.append(f"{int(difference)} paise has no usable SKU aggregate")
    else:
        difference = component_total - recorded_total
        categories = {"Category unavailable": recorded_total} if recorded_total else {}
        complete = False
        notes.append(f"SKU aggregates exceed recorded shop revenue by {int(difference)} paise; detailed categories withheld")
    if aggregates_incomplete:
        notes.append("aggregate read limit reached")
    if catalog_incomplete:
        notes.append("catalog read limit reached")
    if invalid_records:
        notes.append(f"{invalid_records} invalid aggregate records ignored")
    if invalid_daily_revenue:
        notes.append(f"{invalid_daily_revenue} invalid daily revenue aggregates excluded from reconciliation")
    if unmapped:
        notes.append(f"{unmapped} SKUs are missing from the catalog")
    if uncategorized:
        notes.append(f"{uncategorized} catalog products have no category")

    category_rows = [{"category": category, "sales_paise": amount}
                     for category, amount in sorted(categories.items(), key=lambda pair: (-pair[1], pair[0]))]
    category_total = sum((row["sales_paise"] for row in category_rows), Decimal(0))
    authorize_shop(table(), actor_sub, shop_id, "inventory.read")
    return {
        "days": sorted(days, key=lambda item: item["date"]),
        "total_sales_paise": recorded_total,
        "category_revenue": category_rows,
        "category_total_sales_paise": category_total,
        "category_complete": complete,
        "category_note": ("Category revenue fully reconciles to valid recorded shop revenue."
                          if complete else "Partial category coverage. Category totals reconcile only to valid recorded daily revenue; " + "; ".join(notes) + "."),
        "category_coverage": {
            "status": "complete" if complete else "partial",
            "requested_days": calendar_days,
            "aggregate_days_scanned": aggregate_days_scanned,
            "through_date": category_through_date,
            "aggregate_rows_examined": len(rows),
            "aggregate_row_limit": MAX_CATEGORY_AGGREGATES,
            "catalog_complete": not catalog_incomplete,
            "invalid_daily_revenue_aggregates": invalid_daily_revenue,
        },
    }


def handler(event, context):
    """Route every request through verified identity plus current membership."""
    try:
        actor_sub = _claims(event)
        route = event.get("routeKey")
        if route == "GET /v1/shops":
            return _response(200, _list_shops(actor_sub))
        shop_id = _shop_id(event)
        if route in {"GET /v1/shops/{shop_id}/preferences", "PUT /v1/shops/{shop_id}/preferences"}:
            from shared import retail_memory
            authorize_shop(table(), actor_sub, shop_id, "inventory.read")
            if not retail_memory.enabled():
                return _error(404, "memory disabled")
            if route.startswith("PUT "):
                body = _body(event)
                if set(body) != {"preferences"}:
                    raise ValueError("invalid preferences")
                prefs = retail_memory.save_preferences(table(), actor_sub, shop_id, body["preferences"])
            else:
                prefs = retail_memory.read_preferences(table(), actor_sub, shop_id)
            authorize_shop(table(), actor_sub, shop_id, "inventory.read")
            return _response(200, {"preferences": prefs, "retention_days": retail_memory.RETENTION_DAYS})
        if route == "GET /v1/shops/{shop_id}/inventory":
            return _response(200, _inventory(actor_sub, shop_id, event))
        if route == "GET /v1/shops/{shop_id}/sales-summary":
            return _response(200, _sales_summary(actor_sub, shop_id, event))
        if route == "POST /v1/shops/{shop_id}/questions":
            authorize_shop(table(), actor_sub, shop_id, "inventory.read")
            body = _body(event)
            text = body.get("text")
            if set(body) != {"text"} or not isinstance(text, str) or not text.strip() or len(text) > 1000:
                raise ValueError("invalid question")
            command = commands.create_command(shop_id=shop_id, actor_sub=actor_sub, role="ignored",
                                              idempotency_key=_idempotency_key(event),
                                              request={"kind": "QUESTION", "text": text.strip()})
            return _response(202, {"command_id": command["command_id"], "status": command["status"]})
        if route == "POST /v1/shops/{shop_id}/commands":
            authorize_shop(table(), actor_sub, shop_id, "inventory.write")
            command = commands.create_command(shop_id=shop_id, actor_sub=actor_sub, role="ignored",
                                              idempotency_key=_idempotency_key(event), request=_validate_command(_body(event)),
                                              command_id=str(uuid4()), await_confirmation=True)
            return _response(202, {key: command[key] for key in ("command_id", "status", "proposal",
                                                                  "proposal_hash", "confirmation_expires_at")})
        if route == "POST /v1/shops/{shop_id}/commands/{command_id}/confirm":
            command = commands.confirm_command(shop_id, _command_id(event), actor_sub, _proposal_hash(_body(event)))
            return _response(202, {"command_id": command["command_id"], "status": command["status"]})
        if route == "GET /v1/shops/{shop_id}/commands/{command_id}":
            authorize_shop(table(), actor_sub, shop_id, "inventory.read")
            command = commands.get_command(shop_id, _command_id(event))
            if not command or command.get("actor_sub") != actor_sub:
                return _error(404, "command not found")
            return _response(200, {key: command.get(key) for key in ("command_id", "status", "result", "created_at", "updated_at")})
        return _error(404, "not found")
    except AuthorizationDenied:
        return _error(403, "forbidden")
    except commands.IdempotencyConflict:
        return _error(409, "idempotency key conflicts with an existing command")
    except commands.ConfirmationRejected:
        return _error(409, "confirmation rejected")
    except (ValueError, CatalogContractError):
        return _error(400, "invalid request")
    except ClientError as error:
        import logging
        logging.getLogger(__name__).error(
            "Web API AWS failure: operation=%s code=%s",
            error.operation_name,
            error.response.get("Error", {}).get("Code", "Unknown")
        )
        return _error(500, "internal error")
    except Exception as error:
        import logging
        import boto3
        import botocore
        import traceback

        frames = traceback.extract_tb(error.__traceback__)
        frame = frames[-1] if frames else None

        logging.getLogger(__name__).error(
            "Web API failure: type=%s function=%s line=%s boto3=%s botocore=%s",
            type(error).__name__,
            frame.name if frame else "unknown",
            frame.lineno if frame else 0,
            boto3.__version__,
            botocore.__version__
        )

        if "preferences" in event.get("routeKey", ""):
            try:
                from shared import retail_memory
                model = retail_memory.client().meta.service_model
                members = model.operation_model("CreateEvent").input_shape.members
                logging.getLogger(__name__).error(
                    "Memory SDK supports extractionMode: %s",
                    "extractionMode" in members
                )
            except Exception as diagnostic:
                logging.getLogger(__name__).error(
                    "Memory SDK diagnostic: %s",
                    type(diagnostic).__name__
                )

        return _error(500, "internal error")
