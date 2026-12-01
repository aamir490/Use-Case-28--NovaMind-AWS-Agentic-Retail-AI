from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from shared.catalog import (
    AmbiguousProductError,
    CatalogContractError,
    CatalogProduct,
    DuplicateAliasError,
    ShopCatalog,
    UnknownProductError,
    resolve_product,
    validate_paise,
    validate_quantity,
)


def product(sku="SKU-MILK-001", aliases=("milk", "whole milk"), *, shop="casa-01", **overrides):
    values = {"shop_id": shop, "sku": sku, "name": "Whole Milk", "unit": "each", "aliases": aliases,
              "reorder_level": Decimal("2"), "unit_cost_paise": 4_250, "unit_price_paise": 5_000}
    values.update(overrides)
    return CatalogProduct(**values)


def test_sku_is_immutable_and_catalog_item_uses_an_inr_paise_contract():
    item = product()
    with pytest.raises(FrozenInstanceError):
        item.sku = "SKU-MILK-002"
    stored = item.item()
    assert (stored["pk"], stored["sk"], stored["currency"], stored["unit_price_paise"]) == (
        "SHOP#casa-01", "SKU#SKU-MILK-001", "INR", 5_000)


@pytest.mark.parametrize("sku", ("sku-milk-001", "SKU MILK", "SKU", " SKU-MILK-001", "SKU-MILK-001 "))
def test_sku_identifier_is_strict(sku):
    with pytest.raises(CatalogContractError):
        product(sku=sku)


def test_aliases_are_normalized_and_unique_per_shop_only():
    catalog = ShopCatalog("casa-01", (product(aliases=(" Whole   Milk ",)),))
    assert catalog.alias_items()[0]["normalized_alias"] == "whole milk"
    with pytest.raises(DuplicateAliasError):
        ShopCatalog("casa-01", (product(), product("SKU-DAIRY-002", aliases=(" MILK ",))))
    ShopCatalog("rabat-02", (product(shop="rabat-02"),))


@pytest.mark.parametrize("value", (1.5, True, "0", "0.0001", "100000.001", "NaN"))
def test_quantity_validation_rejects_binary_float_invalid_precision_and_invalid_range(value):
    with pytest.raises(CatalogContractError):
        validate_quantity(value)


def test_quantity_and_paise_contracts_preserve_decimal_and_reject_rupee_floats():
    assert validate_quantity("2.500") == Decimal("2.5")
    assert validate_paise(12_345) == 12_345
    with pytest.raises(CatalogContractError):
        validate_paise(123.45)
    with pytest.raises(CatalogContractError):
        product(unit_price_paise=-1)


def test_resolution_is_exact_unknown_and_ambiguous_input_is_rejected():
    milk = product()
    bread = product("SKU-BREAD-001", aliases=("bread",), name="Bread")
    catalog = ShopCatalog("casa-01", (milk, bread))
    assert catalog.resolve(" whole   MILK ").sku == "SKU-MILK-001"
    assert catalog.resolve("SKU-BREAD-001").sku == "SKU-BREAD-001"
    with pytest.raises(UnknownProductError):
        catalog.resolve("yogurt")
    duplicate_data = (milk, product("SKU-DAIRY-002", aliases=("milk",), name="Skim Milk"))
    with pytest.raises(AmbiguousProductError):
        resolve_product(duplicate_data, "milk")
