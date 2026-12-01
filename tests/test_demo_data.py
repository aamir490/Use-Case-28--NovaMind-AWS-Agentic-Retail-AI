from collections import defaultdict
from datetime import date, timedelta
import hashlib
import json
import pytest
from scripts.generate_demo_data import generate, export, SHOPS


@pytest.fixture(scope="module")
def rows():
    return generate(date(2026, 12, 1))


def test_demo_shape_and_isolation(rows):
    assert len({(r["pk"], r["sk"]) for r in rows}) == len(rows)
    assert {r["pk"] for r in rows} == {"SHOP#" + s[0] for s in SHOPS}
    assert not any(r["sk"].startswith(("CMD#", "IDEMPOTENCY#")) for r in rows)
    for shop, _, _ in SHOPS:
        part = [r for r in rows if r["pk"] == "SHOP#" + shop]
        catalog = [r for r in part if r["sk"].startswith("SKU#")]
        assert len(catalog) == 100
        assert len({r["category"] for r in catalog}) == 10
        assert all(r["currency"] == "INR" and type(r["unit_price_paise"]) is int for r in catalog)
        assert len([r for r in part if r["sk"].startswith("ALIAS#")]) == 100
        assert len([r for r in part if r["sk"].startswith("INV#")]) == 100


def test_demo_ledger_reconciles(rows):
    movements = [r for r in rows if r["sk"].startswith("MOV#")]
    assert sum(r["kind"] == "SALE" for r in movements) == 5000
    assert len({r["local_day"] for r in movements if r["kind"] == "SALE"}) == 90
    inventory = defaultdict(int)
    expected = defaultdict(lambda: defaultdict(int))
    for r in sorted(movements, key=lambda x: x["occurred_at"]):
        inventory[(r["pk"], "INV#" + r["sku"])] += r["delta"]
        assert inventory[(r["pk"], "INV#" + r["sku"])] >= 0
        assert type(r["amount_paise"]) is int
        for sk in ("AGG#DAY#" + r["local_day"], "AGG#DAY#" + r["local_day"] + "#SKU#" + r["sku"]):
            a = expected[(r["pk"], sk)]
            a["movement_count"] += 1
            if r["kind"] == "SALE":
                a["sold_quantity"] += r["quantity"]
                a["sales_paise"] += r["amount_paise"]
            else:
                a["restocked_quantity"] += r["quantity"]
                a["restock_cost_paise"] += r["amount_paise"]
    actual = {(r["pk"], r["sk"]): r for r in rows if r["sk"].startswith("AGG#")}
    assert actual.keys() == expected.keys()
    for key, counts in expected.items():
        assert all(actual[key][field] == value for field, value in counts.items())
    assert {(r["pk"], r["sk"]): r["quantity"] for r in rows if r["sk"].startswith("INV#")} == dict(inventory)


def test_demo_export_is_reproducible_and_non_overwriting(tmp_path):
    end = date(2026, 12, 1)
    a, b = tmp_path / "a", tmp_path / "b"
    ma, mb = export(a, end, 2026), export(b, end, 2026)
    assert ma == mb
    assert (a / "items.jsonl").read_bytes() == (b / "items.jsonl").read_bytes()
    assert ma["sha256"] == hashlib.sha256((a / "items.jsonl").read_bytes()).hexdigest()
    with pytest.raises(FileExistsError):
        export(a, end, 2026)
