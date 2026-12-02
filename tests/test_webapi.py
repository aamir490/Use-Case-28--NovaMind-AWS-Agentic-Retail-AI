"""Focused contracts for the Cognito-protected HTTP API."""
import json
from decimal import Decimal
from uuid import uuid4

import pytest

from shared import keys


def event(route, sub="user-01", *, shop=None, command=None, body=None, headers=None, query=None):
    params = {}
    if shop:
        params["shop_id"] = shop
    if command:
        params["command_id"] = command
    return {"routeKey": route, "pathParameters": params,
            "queryStringParameters": query, "headers": headers or {}, "body": body,
            "requestContext": {"authorizer": {"jwt": {"claims": {"token_use": "access", "sub": sub}}}}}


@pytest.fixture
def api(aws):
    from commands import handler as commands
    from webapi import handler

    handler._table = aws["table"]
    commands._table = aws["table"]
    aws["table"].put_item(Item={**keys.membership("user-01", "casa-01"), "state": "ACTIVE", "role": "editor"})
    aws["table"].put_item(Item={**keys.membership("user-02", "casa-01"), "state": "ACTIVE", "role": "editor"})
    return handler, aws["table"]


def body(response):
    return json.loads(response["body"])


def test_list_inventory_and_sales_require_current_membership_and_serialize_decimals(api):
    handler, table = api
    table.put_item(Item={**keys.membership("user-01", "rabat-02"), "state": "INACTIVE", "role": "owner"})
    table.put_item(Item={**keys.inventory("casa-01", "SKU-MILK-001"), "quantity": Decimal("2.5")})
    table.put_item(Item={**keys.daily_shop_aggregate("casa-01", "2026-12-01"),
                         "sold_quantity": Decimal("2.5"), "sales_paise": Decimal("12500")})

    assert body(handler.handler(event("GET /v1/shops"), context=None))["shops"] == [{"shop_id": "casa-01", "role": "editor"}]
    inventory = handler.handler(event("GET /v1/shops/{shop_id}/inventory", shop="casa-01"), context=None)
    assert body(inventory)["items"] == [{"sku": "SKU-MILK-001", "quantity": "2.5"}]
    sales = handler.handler(event("GET /v1/shops/{shop_id}/sales-summary", shop="casa-01",
                                  query={"from": "2026-12-01", "to": "2026-12-01"}), context=None)
    assert body(sales)["days"] == [{"date": "2026-12-01", "sold_quantity": "2.5", "sales_paise": "12500"}]
    assert handler.handler(event("GET /v1/shops/{shop_id}/inventory", shop="rabat-02"), context=None)["statusCode"] == 403


def test_sales_category_revenue_is_shop_scoped_and_reconciled(api):
    handler, table = api
    day = "2026-12-01"
    table.put_item(Item={**keys.daily_shop_aggregate("casa-01", day),
                         "sold_quantity": Decimal("10"), "sales_paise": Decimal("1000")})
    for sku, amount in [("SKU-A", 600), ("SKU-B", 250), ("SKU-MISSING", 100)]:
        table.put_item(Item={**keys.daily_sku_aggregate("casa-01", day, sku),
                             "sold_quantity": Decimal("1"), "sales_paise": Decimal(amount)})
    table.put_item(Item={**keys.sku("casa-01", "SKU-A"), "name": "Curd", "category": "Dairy"})
    table.put_item(Item={**keys.sku("casa-01", "SKU-B"), "name": "Oil"})
    table.put_item(Item={**keys.sku("rabat-02", "SKU-A"), "name": "Wrong shop", "category": "Other"})

    response = handler.handler(event("GET /v1/shops/{shop_id}/sales-summary", shop="casa-01",
                                     query={"from": day, "to": day}), context=None)
    result = body(response)

    assert result["total_sales_paise"] == "1000"
    assert result["category_total_sales_paise"] == "1000"
    assert result["category_revenue"] == [
        {"category": "Dairy", "sales_paise": "600"},
        {"category": "Uncategorized", "sales_paise": "250"},
        {"category": "Unmapped products", "sales_paise": "100"},
        {"category": "Unattributed sales", "sales_paise": "50"},
    ]
    assert result["category_complete"] is False
    assert "missing from the catalog" in result["category_note"]
    assert "Wrong shop" not in response["body"]


def test_sales_category_breakdown_withholds_inconsistent_components(api):
    handler, table = api
    day = "2026-12-01"
    table.put_item(Item={**keys.daily_shop_aggregate("casa-01", day),
                         "sold_quantity": Decimal("1"), "sales_paise": Decimal("100")})
    table.put_item(Item={**keys.daily_sku_aggregate("casa-01", day, "SKU-A"),
                         "sold_quantity": Decimal("1"), "sales_paise": Decimal("200")})
    table.put_item(Item={**keys.sku("casa-01", "SKU-A"), "name": "Curd", "category": "Dairy"})

    result = body(handler.handler(event("GET /v1/shops/{shop_id}/sales-summary", shop="casa-01",
                                        query={"from": day, "to": day}), context=None))

    assert result["category_revenue"] == [{"category": "Category unavailable", "sales_paise": "100"}]
    assert result["category_total_sales_paise"] == result["total_sales_paise"] == "100"
    assert result["category_complete"] is False
    assert "detailed categories withheld" in result["category_note"]


def test_sales_category_limit_never_truncates_primary_daily_totals(api, monkeypatch):
    handler, table = api
    monkeypatch.setattr(handler, "MAX_CATEGORY_AGGREGATES", 1)
    for day, units, revenue, sku in [
        ("2026-12-01", 2, 100, "SKU-A"),
        ("2026-12-02", 3, 200, "SKU-B"),
    ]:
        table.put_item(Item={**keys.daily_shop_aggregate("casa-01", day),
                             "sold_quantity": Decimal(units), "sales_paise": Decimal(revenue)})
        table.put_item(Item={**keys.daily_sku_aggregate("casa-01", day, sku),
                             "sold_quantity": Decimal(units), "sales_paise": Decimal(revenue)})
        table.put_item(Item={**keys.sku("casa-01", sku), "name": sku, "category": "Dairy"})

    result = body(handler.handler(event("GET /v1/shops/{shop_id}/sales-summary", shop="casa-01",
                                        query={"from": "2026-12-01", "to": "2026-12-02"}), context=None))

    assert result["days"] == [
        {"date": "2026-12-01", "sold_quantity": "2", "sales_paise": "100"},
        {"date": "2026-12-02", "sold_quantity": "3", "sales_paise": "200"},
    ]
    assert result["total_sales_paise"] == result["category_total_sales_paise"] == "300"
    assert result["category_complete"] is False
    assert result["category_coverage"] == {
        "status": "partial",
        "requested_days": 2,
        "aggregate_days_scanned": 0,
        "through_date": None,
        "aggregate_rows_examined": 1,
        "aggregate_row_limit": 1,
        "catalog_complete": True,
        "invalid_daily_revenue_aggregates": 0,
    }
    assert "aggregate read limit reached" in result["category_note"]


def test_sales_invalid_daily_revenue_cannot_report_complete_reconciliation(api):
    handler, table = api
    day = "2026-12-01"
    table.put_item(Item={**keys.daily_shop_aggregate("casa-01", day),
                         "sold_quantity": Decimal("4"), "sales_paise": Decimal("1.5")})

    result = body(handler.handler(event("GET /v1/shops/{shop_id}/sales-summary", shop="casa-01",
                                        query={"from": day, "to": day}), context=None))

    assert result["days"] == [{"date": day, "sold_quantity": "4", "sales_paise": "1.5"}]
    assert result["total_sales_paise"] == "0"
    assert result["category_complete"] is False
    assert result["category_coverage"]["invalid_daily_revenue_aggregates"] == 1
    assert "invalid daily revenue aggregates excluded" in result["category_note"]


def test_sales_unattributed_fallback_adds_to_existing_category_revenue(api):
    handler, table = api
    day = "2026-12-01"
    table.put_item(Item={**keys.daily_shop_aggregate("casa-01", day),
                         "sold_quantity": Decimal("2"), "sales_paise": Decimal("100")})
    table.put_item(Item={**keys.daily_sku_aggregate("casa-01", day, "SKU-A"),
                         "sold_quantity": Decimal("1"), "sales_paise": Decimal("60")})
    table.put_item(Item={**keys.sku("casa-01", "SKU-A"), "name": "Special",
                         "category": "Unattributed sales"})

    result = body(handler.handler(event("GET /v1/shops/{shop_id}/sales-summary", shop="casa-01",
                                        query={"from": day, "to": day}), context=None))

    assert result["category_revenue"] == [{"category": "Unattributed sales", "sales_paise": "100"}]
    assert result["category_total_sales_paise"] == result["total_sales_paise"] == "100"


def test_command_submission_is_owner_scoped_idempotent_and_awaits_confirmation(api):
    handler, table = api
    key = str(uuid4())
    request = json.dumps({"request": {"kind": "RESTOCK", "lines": [{"sku": "SKU-MILK-001", "quantity": 2}]}})
    first = handler.handler(event("POST /v1/shops/{shop_id}/commands", shop="casa-01", body=request,
                                  headers={"idempotency-key": key}), context=None)
    retry = handler.handler(event("POST /v1/shops/{shop_id}/commands", shop="casa-01", body=request,
                                  headers={"idempotency-key": key}), context=None)
    first_body, retry_body = body(first), body(retry)
    stored = table.get_item(Key=keys.command("casa-01", first_body["command_id"]))["Item"]
    assert first_body == retry_body
    assert stored["status"] == "AWAITING_CONFIRMATION" and stored["publish_state"] == "NOT_REQUESTED"
    assert "GSI1PK" not in stored

    other = handler.handler(event("POST /v1/shops/{shop_id}/commands", sub="user-02", shop="casa-01", body=request,
                                  headers={"idempotency-key": key}), context=None)
    assert body(other)["command_id"] != first_body["command_id"]
    assert handler.handler(event("GET /v1/shops/{shop_id}/commands/{command_id}", sub="user-02", shop="casa-01",
                                 command=first_body["command_id"]), context=None)["statusCode"] == 404


def test_confirmation_is_actor_bound_single_use_and_rechecks_current_write_access(api):
    handler, table = api
    request = json.dumps({"request": {"kind": "RESTOCK", "lines": [
        {"sku": "SKU-MILK-001", "quantity": 1}, {"sku": "SKU-BREAD-001", "quantity": "2"}]}})
    created = body(handler.handler(event("POST /v1/shops/{shop_id}/commands", shop="casa-01", body=request,
                                         headers={"idempotency-key": str(uuid4())}), context=None))
    command_id, proposal_hash = created["command_id"], created["proposal_hash"]
    assert created["proposal"] == {"kind": "RESTOCK", "lines": [
        {"sku": "SKU-BREAD-001", "quantity": "2"}, {"sku": "SKU-MILK-001", "quantity": "1"}]}

    confirm = event("POST /v1/shops/{shop_id}/commands/{command_id}/confirm", shop="casa-01", command=command_id,
                    body=json.dumps({"proposal_hash": proposal_hash}))
    assert handler.handler(confirm, context=None)["statusCode"] == 202
    assert handler.handler(confirm, context=None)["statusCode"] == 202
    stored = table.get_item(Key=keys.command("casa-01", command_id))["Item"]
    assert stored["status"] == "CONFIRMED" and stored["confirmed_proposal_hash"] == proposal_hash

    assert handler.handler(event("POST /v1/shops/{shop_id}/commands/{command_id}/confirm", sub="user-02", shop="casa-01",
                                 command=command_id, body=json.dumps({"proposal_hash": proposal_hash})), context=None)["statusCode"] == 409
    table.update_item(Key=keys.membership("user-01", "casa-01"), UpdateExpression="SET #state=:inactive",
                      ExpressionAttributeNames={"#state": "state"}, ExpressionAttributeValues={":inactive": "INACTIVE"})
    assert handler.handler(confirm, context=None)["statusCode"] == 403


def test_confirmation_rejects_tampered_and_expired_proposals(api):
    handler, table = api
    request = json.dumps({"request": {"kind": "SALE", "lines": [{"sku": "SKU-MILK-001", "quantity": 1}]}})
    created = body(handler.handler(event("POST /v1/shops/{shop_id}/commands", shop="casa-01", body=request,
                                         headers={"idempotency-key": str(uuid4())}), context=None))
    command_id = created["command_id"]
    route = "POST /v1/shops/{shop_id}/commands/{command_id}/confirm"
    assert handler.handler(event(route, shop="casa-01", command=command_id,
                                 body=json.dumps({"proposal_hash": "0" * 64})), context=None)["statusCode"] == 409
    table.update_item(Key=keys.command("casa-01", command_id), UpdateExpression="SET confirmation_expires_at=:expired",
                      ExpressionAttributeValues={":expired": "2000-01-01T00:00:00Z"})
    assert handler.handler(event(route, shop="casa-01", command=command_id,
                                 body=json.dumps({"proposal_hash": created["proposal_hash"]})), context=None)["statusCode"] == 409


def test_api_rejects_unverified_or_malformed_requests(api):
    handler, _table = api
    bad_token = event("GET /v1/shops")
    bad_token["requestContext"]["authorizer"]["jwt"]["claims"]["token_use"] = "id"
    assert handler.handler(bad_token, context=None)["statusCode"] == 403
    assert handler.handler(event("POST /v1/shops/{shop_id}/commands", shop="casa-01", body="{}",
                                 headers={"idempotency-key": "not-a-uuid"}), context=None)["statusCode"] == 400


def test_viewer_can_submit_question_but_cannot_submit_mutation(api):
    handler, table = api
    table.put_item(Item={**keys.membership("user-01", "casa-01"), "state": "ACTIVE", "role": "viewer"})
    response = handler.handler(event("POST /v1/shops/{shop_id}/questions", shop="casa-01",
                                     body=json.dumps({"text": "How much milk?"}),
                                     headers={"idempotency-key": str(uuid4())}), None)
    assert response["statusCode"] == 202
    command = table.get_item(Key=keys.command("casa-01", body(response)["command_id"]))["Item"]
    assert command["status"] == "ACCEPTED" and command["actor_sub"] == "user-01"
    assert command["request"] == {"kind": "QUESTION", "text": "How much milk?"}
    response = handler.handler(event("POST /v1/shops/{shop_id}/commands", shop="casa-01",
                                     body=json.dumps({"request": {"kind": "RESTOCK", "lines": [{"sku": "SKU-MILK-001", "quantity": 1}]}}),
                                     headers={"idempotency-key": str(uuid4())}), None)
    assert response["statusCode"] == 403



def test_inventory_catalog_enrichment(api):
    handler, table = api

    for sku, name, category, quantity, level in [
        ("SKU-A", "Curd 400 g", "Dairy", 2, 10),
        ("SKU-B", "Soybean oil 1 L", "Cooking oils", 0, 5),
    ]:
        table.put_item(Item={
            **keys.inventory("casa-01", sku),
            "quantity": Decimal(quantity)
        })
        table.put_item(Item={
            **keys.sku("casa-01", sku),
            "name": name,
            "category": category,
            "unit": "pack",
            "reorder_level": Decimal(level)
        })

    table.put_item(Item={
        **keys.sku("rabat-02", "SKU-A"),
        "name": "Other shop product"
    })

    route = "GET /v1/shops/{shop_id}/inventory"

    response = handler.handler(
        event(route, shop="casa-01", query={"limit": "1"}),
        context=None
    )

    assert response["statusCode"] == 200
    first = body(response)

    assert first["items"] == [{
        "sku": "SKU-A",
        "quantity": "2",
        "name": "Curd 400 g",
        "category": "Dairy",
        "unit": "pack",
        "reorder_level": "10"
    }]

    assert first["next_cursor"]

    second = body(handler.handler(
        event(route, shop="casa-01", query={
            "limit": "1",
            "cursor": first["next_cursor"]
        }),
        context=None
    ))

    assert second["items"][0]["name"] == "Soybean oil 1 L"
    assert second["items"][0]["quantity"] == "0"

    assert handler.handler(
        event(route, shop="rabat-02"),
        context=None
    )["statusCode"] == 403
