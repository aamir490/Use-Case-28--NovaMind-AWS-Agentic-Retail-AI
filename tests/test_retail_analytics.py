"""Read-only BI calculations and authorized MCP integration."""
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from shared import keys, retail_analytics as analytics
from tools import handler as tools
from commands import handler as commands
from test_retail_execution import retail, make_command, published


@pytest.mark.parametrize("stock,threshold,sold,expected", [(3, 5, 28, 11), (20, 5, 28, 0), (0, 6, 0, 6)])
def test_reorder_calculations(stock, threshold, sold, expected):
    result = analytics.reorder_metrics(stock, threshold, sold)
    assert result["suggested_reorder_units"] == expected
    assert result["days_of_cover"] is None if sold == 0 else result["days_of_cover"] is not None


def test_invalid_quantities_fail_closed():
    with pytest.raises(ValueError):
        analytics.reorder_metrics(-1, 5, 20)
    with pytest.raises(ValueError):
        analytics.reorder_metrics(0.1, 5, 20)


def _seed(table):
    shop = "casa-01"
    sku = "SKU-MILK-001"
    for tenant, name in ((shop, "Toned milk"), ("other-shop", "Secret milk")):
        table.put_item(Item={**keys.sku(tenant, sku), "sku": sku, "name": name, "unit": "pack",
                             "aliases": ["doodh"], "category": "Dairy", "reorder_level": 5,
                             "unit_price_paise": 500, "unit_cost_paise": 300, "currency": "INR"})
    table.put_item(Item={**keys.inventory(shop, sku), "quantity": 3})
    return shop, sku


def _call(lease, name, **kwargs):
    context = SimpleNamespace(client_context=SimpleNamespace(custom={"bedrockAgentCoreToolName": "shop-tools___" + name}))
    args = {"shop_id": lease["shop_id"], "command_id": lease["command_id"],
            "lease_epoch": str(lease["lease_epoch"]), "execution_token": lease["execution_token"]}
    return tools.retail_handler({**args, **kwargs}, context)


def _lease(retail):
    row = make_command({"kind": "QUESTION", "text": "Find milk and reorder insights"})
    published(retail, row)
    return commands.acquire_lease("casa-01", row["command_id"])


def test_mcp_product_search_is_scoped_and_alias_aware(retail):
    shop, sku = _seed(retail)
    lease = _lease(retail)
    for query in ("milk", "DOODH", sku, "dairy"):
        result = _call(lease, "find_products", query=query)
        assert [x["name"] for x in result["items"]] == ["Toned milk"]
    assert _call(lease, "find_products", query="milk", shop_id="other-shop").get("error")
    assert _call(lease, "find_products", query="").get("error")
    assert _call(lease, "record_inventory_movement").get("error")


def test_mcp_sales_summary_totals_and_reorder_use_authorized_ledger(retail):
    shop, sku = _seed(retail)
    end = date.fromisoformat(tools.shop_day(shop, "")) - timedelta(days=1)
    day = end.isoformat()
    retail.put_item(Item={**keys.daily_sku_aggregate(shop, day, sku), "sold_quantity": 28, "sales_paise": 14000})
    retail.put_item(Item={**keys.daily_shop_aggregate(shop, day), "sold_quantity": 28, "sales_paise": 14000})
    lease = _lease(retail)
    summary = _call(lease, "get_sales_summary", from_date=day, to_date=day, sku=sku)
    assert summary["total_sales_paise"] == 14000
    assert summary["total_sold_quantity"] == "28"
    assert summary["recorded_days"] == 1
    for selected in ({}, {"sku": sku}):
        result = _call(lease, "get_reorder_insights", **selected)
        assert result["items"][0]["suggested_reorder_units"] == "11"
        assert result["items"][0]["recorded_aggregate_days"] == 1
    assert retail.get_item(Key=keys.inventory(shop, sku))["Item"]["quantity"] == 3
    retail.put_item(Item={**keys.membership("user-01", shop), "state": "INACTIVE", "role": "editor"})
    assert _call(lease, "get_reorder_insights").get("error")


def test_no_history_and_missing_inventory_are_not_invented(retail):
    shop, sku = _seed(retail)
    end = date.fromisoformat(tools.shop_day(shop, "")) - timedelta(days=1)
    lease = _lease(retail)
    result = _call(lease, "get_reorder_insights", sku=sku)
    assert result["products_without_recorded_history"] == 1
    assert result["items"][0]["days_of_cover"] is None
    retail.delete_item(Key=keys.inventory(shop, sku))
    result = _call(lease, "get_reorder_insights", sku=sku)
    assert result["items"] == []
    assert result["products_missing_stock_or_threshold"] == 1
    assert _call(lease, "get_sales_summary", from_date=(end-timedelta(days=31)).isoformat(), to_date=end.isoformat()).get("error")
