"""Stock and sales tools: exactly once per message, one shop only."""
from types import SimpleNamespace

import pytest


def call(tool, shop="casa-01", msg="wamid.A", at="2026-11-29T10:00:00Z", **args):
    from tools.handler import handler
    ctx = SimpleNamespace(client_context=SimpleNamespace(custom={"bedrockAgentCoreToolName": f"shop-tools___{tool}"}))
    return handler({"shop_id": shop, "message_id": msg, "at": at, **args}, ctx)


@pytest.fixture
def shop(aws):
    from tools import handler as t
    t._table = None
    aws["table"].put_item(Item={"pk": "SHOP#casa-01", "sk": "META", "name": "Corner shop"})
    aws["table"].put_item(Item={"pk": "SHOP#rabat-02", "sk": "META", "name": "Other shop"})
    return aws


def test_restock_then_sale_updates_stock(shop):
    assert call("record_restock", items=[{"product": "Milk", "quantity": 24}])["received"][0]["stock"] == 24
    out = call("record_sale", msg="wamid.B", items=[{"product": "milk ", "quantity": 3}, {"product": "bread", "quantity": 2}])
    assert [(s["product"], s["stock"]) for s in out["sold"]] == [("milk", 21), ("bread", -2)]
    assert call("get_stock", products=["MILK"]) == {"stock": {"milk": 21.0}, "unknown": []}


def test_a_retried_message_never_counts_twice(shop):
    call("record_sale", items=[{"product": "bread", "quantity": 3}])
    again = call("record_sale", items=[{"product": "bread", "quantity": 3}])
    assert again["sold"][0]["status"] == "already recorded" and again["sold"][0]["stock"] == -3
    assert call("sales_today")["sold"] == {"bread": 3.0}


def test_count_sets_the_stock(shop):
    call("record_sale", items=[{"product": "sugar", "quantity": 2}])
    assert call("set_stock", msg="wamid.C", product="sugar", quantity=10)["counted"][0]["stock"] == 10


def test_sales_today_uses_the_shop_day(shop):
    call("record_sale", at="2026-11-28T23:30:00Z", items=[{"product": "bread", "quantity": 5}])   # 00:30 in Casablanca
    call("record_sale", msg="wamid.B", at="2026-11-29T09:00:00Z", items=[{"product": "bread", "quantity": 1}])
    out = call("sales_today", at="2026-11-29T12:00:00Z")
    assert out == {"day": "2026-11-29", "sold": {"bread": 6.0}}


def test_shops_never_see_each_other(shop):
    call("record_restock", items=[{"product": "milk", "quantity": 24}])
    assert call("get_stock", shop="rabat-02")["stock"] == {}


def test_bad_input_is_refused(shop):
    assert "error" in call("record_sale", items=[{"product": "milk", "quantity": -5}])
    assert "error" in call("record_sale", items=[])
    assert "error" in call("record_sale", shop="SHOP#casa-01", items=[{"product": "milk", "quantity": 1}])
    assert call("record_sale", shop="ghost", items=[{"product": "milk", "quantity": 1}]) == {"error": "unknown shop"}
    assert "error" in call("delete_everything")
