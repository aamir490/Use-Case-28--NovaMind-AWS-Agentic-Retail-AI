
from datetime import date
from decimal import Decimal

import pytest

from shared.retail_analytics import format_inr_paise, sales_summary


@pytest.mark.parametrize("paise, expected", [
    (0, "\u20b90.00"),
    (1, "\u20b90.01"),
    (99, "\u20b90.99"),
    (100, "\u20b91.00"),
    (7122800, "\u20b971,228.00"),
    (28528900, "\u20b92,85,289.00"),
    (123456789, "\u20b912,34,567.89"),
])
def test_exact_inr_formatting(paise, expected):
    assert format_inr_paise(paise) == expected


@pytest.mark.parametrize("bad", [
    -1, True, 1.5, "100", None
])
def test_invalid_paise_rejected(bad):
    with pytest.raises(ValueError):
        format_inr_paise(bad)


def test_mumbai_seven_day_financial_regression():
    amounts = [
        1079500, 1194900, 569400, 1078300,
        1079300, 1083700, 1037700,
    ]
    quantities = [59, 52, 39, 59, 45, 61, 55]
    records = iter(zip(amounts, quantities))

    class FakeTable:
        def get_item(self, **kwargs):
            amount, quantity = next(records)
            return {"Item": {
                "sales_paise": Decimal(amount),
                "sold_quantity": Decimal(quantity),
            }}

    result = sales_summary(
        FakeTable(), "demo-mumbai",
        date(2026, 11, 25), date(2026, 12, 1)
    )

    assert result["total_sales_paise"] == 7122800
    assert result["total_sales_display"] == "\u20b971,228.00"
    assert result["total_sold_quantity"] == 370
    assert result["days"][0]["sales_display"] == "\u20b910,795.00"
