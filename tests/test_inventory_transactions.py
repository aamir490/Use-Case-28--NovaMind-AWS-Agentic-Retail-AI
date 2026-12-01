"""F-03 transaction contract tests; the primitive is not yet exposed through MCP."""
from decimal import Decimal
from uuid import uuid4

import pytest

from shared import keys
from tools.handler import (
    ConfirmationRequiredError,
    InsufficientStockError,
    InventoryTransactionError,
    StaleLeaseError,
    _paise_from_ddb,
    apply_inventory_movement,
    normalize_movement_lines,
)
from shared.mutations import proposal, proposal_hash


@pytest.fixture
def transaction_shop(aws):
    from tools import handler as tools
    tools._table = None
    table = aws["table"]
    table.put_item(Item={"pk": "SHOP#casa-01", "sk": "META", "currency": "INR", "timezone": "Asia/Kolkata"})
    table.put_item(Item={**keys.membership("user-01", "casa-01"), "state": "ACTIVE", "role": "editor"})
    return table


def seed_catalog(table, sku, *, price=500, cost=300):
    table.put_item(Item={**keys.sku("casa-01", sku), "sku": sku, "currency": "INR",
                          "unit_price_paise": price, "unit_cost_paise": cost})


def seed_inventory(table, sku, quantity):
    table.put_item(Item={**keys.inventory("casa-01", sku), "quantity": Decimal(str(quantity))})


def movement(command_id, kind, lines):
    return {"shop_id": "casa-01", "command_id": command_id, "kind": kind, "lines": lines,
            "occurred_at": "2026-11-29T10:00:00Z"}


def confirmed_movement(table, command_id, kind, lines, *, lease_epoch=1):
    preview = proposal(kind, lines)
    expires_at = "2030-01-01T00:00:00Z"
    digest = proposal_hash(shop_id="casa-01", actor_sub="user-01", command_id=command_id, proposal=preview,
                           expires_at=expires_at)
    table.put_item(Item={**keys.command("casa-01", command_id), "command_id": command_id, "shop_id": "casa-01",
                         "actor_sub": "user-01", "status": "PROCESSING", "lease_epoch": lease_epoch,
                         "lease_expires_at": "2030-01-01T00:00:00Z", "confirmation_expires_at": expires_at, "proposal": preview,
                         "proposal_hash": digest, "confirmed_proposal_hash": digest, "result": None})
    request = movement(command_id, kind, lines)
    request.update(lease_epoch=lease_epoch, lease_checked_at="2026-11-29T10:01:00Z")
    return request


def quantity(table, sku):
    item = table.get_item(Key=keys.inventory("casa-01", sku)).get("Item")
    return item and item["quantity"]


def test_ddb_paise_conversion_accepts_only_finite_integral_nonnegative_decimals():
    assert _paise_from_ddb(Decimal("500")) == 500
    assert _paise_from_ddb(Decimal("0")) == 0
    for value in (Decimal("1.5"), Decimal("-1"), Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity"), "500", 500.0):
        with pytest.raises(ValueError):
            _paise_from_ddb(value)


def test_multi_sku_sale_rolls_back_every_item_when_one_line_has_insufficient_stock(transaction_shop):
    first, second = "SKU-MILK-001", "SKU-BREAD-001"
    for sku in (first, second):
        seed_catalog(transaction_shop, sku)
    seed_inventory(transaction_shop, first, 5)
    seed_inventory(transaction_shop, second, 1)
    command_id = str(uuid4())

    with pytest.raises(InsufficientStockError):
        apply_inventory_movement(confirmed_movement(transaction_shop, command_id, "SALE", [{"sku": first, "quantity": 2},
                                                                                              {"sku": second, "quantity": 2}]))

    assert (quantity(transaction_shop, first), quantity(transaction_shop, second)) == (Decimal("5"), Decimal("1"))
    assert transaction_shop.get_item(Key=keys.command("casa-01", command_id))["Item"]["status"] == "PROCESSING"
    assert transaction_shop.get_item(Key=keys.daily_shop_aggregate("casa-01", "2026-11-29")).get("Item") is None


def test_same_command_and_normalized_payload_is_a_durable_idempotent_retry(transaction_shop):
    sku, command_id = "SKU-MILK-001", str(uuid4())
    seed_catalog(transaction_shop, sku)
    request = confirmed_movement(transaction_shop, command_id, "RESTOCK", [{"sku": sku, "quantity": 2}])
    first = apply_inventory_movement(request)
    retry = apply_inventory_movement(request)

    assert first["idempotent"] is False and retry["idempotent"] is True
    assert quantity(transaction_shop, sku) == Decimal("2")
    event = transaction_shop.get_item(Key=keys.movement("casa-01", "2026-11-29T10:00:00Z", command_id, sku))["Item"]
    assert (event["kind"], event["delta"], event["currency"]) == ("RESTOCK", Decimal("2"), "INR")
    sku_aggregate = transaction_shop.get_item(Key=keys.daily_sku_aggregate("casa-01", "2026-11-29", sku))["Item"]
    shop_aggregate = transaction_shop.get_item(Key=keys.daily_shop_aggregate("casa-01", "2026-11-29"))["Item"]
    assert (sku_aggregate["restocked_quantity"], sku_aggregate["restock_cost_paise"],
            shop_aggregate["restocked_quantity"]) == (Decimal("2"), Decimal("600"), Decimal("2"))


def test_same_command_with_a_conflicting_payload_is_rejected(transaction_shop):
    sku, command_id = "SKU-MILK-001", str(uuid4())
    seed_catalog(transaction_shop, sku)
    apply_inventory_movement(confirmed_movement(transaction_shop, command_id, "RESTOCK", [{"sku": sku, "quantity": 2}]))

    with pytest.raises(ConfirmationRequiredError):
        apply_inventory_movement({**movement(command_id, "RESTOCK", [{"sku": sku, "quantity": 3}]),
                                  "lease_epoch": 1, "lease_checked_at": "2026-11-29T10:01:00Z"})
    assert quantity(transaction_shop, sku) == Decimal("2")


def test_sale_duplicate_skus_are_combined_but_count_adjustments_reject_duplicates(transaction_shop):
    sku = "SKU-MILK-001"
    seed_catalog(transaction_shop, sku)
    seed_inventory(transaction_shop, sku, 5)
    command_id = str(uuid4())
    result = apply_inventory_movement(confirmed_movement(transaction_shop, command_id, "SALE", [{"sku": sku, "quantity": 1},
                                                                                                    {"sku": sku, "quantity": 2}]))

    assert result["lines"] == [{"sku": sku, "quantity": Decimal("3"), "delta": Decimal("-3")}]
    assert quantity(transaction_shop, sku) == Decimal("2")
    with pytest.raises(InventoryTransactionError):
        normalize_movement_lines("COUNT_ADJUSTMENT", [{"sku": sku, "quantity": 2}, {"sku": sku, "quantity": 3}])


def test_transaction_rejects_more_than_twenty_five_lines_before_writing():
    lines = [{"sku": f"SKU-ITEM-{index:03d}", "quantity": 1} for index in range(26)]
    with pytest.raises(InventoryTransactionError, match="1 to 25"):
        normalize_movement_lines("RESTOCK", lines)


def test_stale_fencing_epoch_cannot_commit_inventory_or_terminal_result(transaction_shop):
    sku, command_id = "SKU-MILK-001", str(uuid4())
    seed_catalog(transaction_shop, sku)
    seed_inventory(transaction_shop, sku, 5)
    request = confirmed_movement(transaction_shop, command_id, "SALE", [{"sku": sku, "quantity": 1}], lease_epoch=2)
    request.update(lease_epoch=1)

    with pytest.raises(StaleLeaseError):
        apply_inventory_movement(request)
    assert quantity(transaction_shop, sku) == Decimal("5")
    command = transaction_shop.get_item(Key=keys.command("casa-01", command_id))["Item"]
    assert command["status"] == "PROCESSING" and command["lease_epoch"] == 2 and command["result"] is None


def test_unconfirmed_or_tampered_proposals_cannot_commit(transaction_shop):
    sku, command_id = "SKU-MILK-001", str(uuid4())
    seed_catalog(transaction_shop, sku)
    request = movement(command_id, "RESTOCK", [{"sku": sku, "quantity": 1}])
    request.update(lease_epoch=1, lease_checked_at="2026-11-29T10:01:00Z")
    with pytest.raises(StaleLeaseError):
        apply_inventory_movement(request)

    request = confirmed_movement(transaction_shop, command_id, "RESTOCK", [{"sku": sku, "quantity": 1}])
    request["lines"] = [{"sku": sku, "quantity": 2}]
    with pytest.raises(ConfirmationRequiredError):
        apply_inventory_movement(request)
