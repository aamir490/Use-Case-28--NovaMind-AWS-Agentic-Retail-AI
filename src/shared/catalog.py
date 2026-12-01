"""Pure catalog contracts for the NovaMind inventory ledger.

This module intentionally performs no DynamoDB writes. Persistence code must use
``keys.sku`` for products and conditionally create every ``keys.alias`` record.
"""
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import re
import unicodedata

from shared import keys

MAX_QUANTITY = Decimal("100000")
MAX_PAISE = 1_000_000_000_000
_SHOP_ID = re.compile(r"[a-z0-9-]{1,40}")
_SKU = re.compile(r"[A-Z][A-Z0-9-]{3,39}")
_UNIT = re.compile(r"[a-z]{1,16}")


class CatalogContractError(ValueError):
    """Base error for data rejected before a command is proposed."""


class UnknownProductError(CatalogContractError):
    pass


class AmbiguousProductError(CatalogContractError):
    pass


class DuplicateAliasError(CatalogContractError):
    pass


def _text(value: object, label: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise CatalogContractError(f"{label} must be a string")
    value = value.strip()
    if not value or len(value) > maximum or any(ord(char) < 32 for char in value):
        raise CatalogContractError(f"invalid {label}")
    return value


def validate_shop_id(value: object) -> str:
    value = _text(value, "shop_id", 40)
    if not _SHOP_ID.fullmatch(value):
        raise CatalogContractError("invalid shop_id")
    return value


def validate_sku(value: object) -> str:
    if not isinstance(value, str) or value != value.strip():
        raise CatalogContractError("sku must not have leading or trailing whitespace")
    value = _text(value, "sku", 40)
    if value != value.upper() or not _SKU.fullmatch(value):
        raise CatalogContractError("sku must be an immutable uppercase identifier")
    return value


def normalize_alias(value: object) -> str:
    """Return the only representation used for shop-local alias uniqueness."""
    value = _text(value, "alias", 80)
    normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value).casefold())
    if not normalized:
        raise CatalogContractError("invalid alias")
    return normalized


def validate_quantity(value: object, *, allow_zero: bool = False) -> Decimal:
    """Accept Decimal, integer, or decimal text; never accept binary float."""
    if isinstance(value, bool) or isinstance(value, float) or not isinstance(value, (Decimal, int, str)):
        raise CatalogContractError("quantity must be Decimal, integer, or decimal text")
    try:
        quantity = Decimal(value)
    except (InvalidOperation, ValueError):
        raise CatalogContractError("invalid quantity") from None
    if not quantity.is_finite() or quantity > MAX_QUANTITY or quantity < 0:
        raise CatalogContractError("invalid quantity")
    if quantity == 0 and not allow_zero:
        raise CatalogContractError("quantity must be positive")
    if quantity.as_tuple().exponent < -3:
        raise CatalogContractError("quantity supports at most three decimal places")
    return quantity.normalize() if quantity else Decimal(0)


def validate_paise(value: object) -> int:
    """INR minor units: a non-negative integer paise amount, never a float."""
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_PAISE:
        raise CatalogContractError("amount must be an integer number of paise")
    return value


@dataclass(frozen=True, slots=True)
class CatalogProduct:
    shop_id: str
    sku: str
    name: str
    unit: str
    aliases: tuple[str, ...]
    reorder_level: Decimal
    unit_cost_paise: int
    unit_price_paise: int
    currency: str = "INR"

    def __post_init__(self) -> None:
        if not isinstance(self.aliases, tuple):
            raise CatalogContractError("aliases must be an immutable tuple")
        name = _text(self.name, "name", 120)
        unit = _text(self.unit, "unit", 16).lower()
        if not _UNIT.fullmatch(unit):
            raise CatalogContractError("invalid unit")
        normalized_aliases = tuple(normalize_alias(alias) for alias in self.aliases)
        if len(set(normalized_aliases)) != len(normalized_aliases):
            raise DuplicateAliasError("duplicate normalized aliases for SKU")
        if self.currency != "INR":
            raise CatalogContractError("catalog currency must be INR")
        object.__setattr__(self, "shop_id", validate_shop_id(self.shop_id))
        object.__setattr__(self, "sku", validate_sku(self.sku))
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "unit", unit)
        object.__setattr__(self, "aliases", normalized_aliases)
        object.__setattr__(self, "reorder_level", validate_quantity(self.reorder_level, allow_zero=True))
        object.__setattr__(self, "unit_cost_paise", validate_paise(self.unit_cost_paise))
        object.__setattr__(self, "unit_price_paise", validate_paise(self.unit_price_paise))

    @property
    def alias_terms(self) -> tuple[str, ...]:
        """Name is an implicit searchable alias; explicit aliases remain persisted."""
        return (normalize_alias(self.name), *self.aliases)

    def item(self) -> dict:
        return {
            **keys.sku(self.shop_id, self.sku),
            "shop_id": self.shop_id,
            "sku": self.sku,
            "name": self.name,
            "unit": self.unit,
            "aliases": list(self.aliases),
            "reorder_level": self.reorder_level,
            "unit_cost_paise": self.unit_cost_paise,
            "unit_price_paise": self.unit_price_paise,
            "currency": "INR",
        }


@dataclass(frozen=True, slots=True)
class ShopCatalog:
    shop_id: str
    products: tuple[CatalogProduct, ...]
    _by_sku: dict[str, CatalogProduct] = field(init=False, repr=False, compare=False)
    _by_alias: dict[str, str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        shop_id = validate_shop_id(self.shop_id)
        if not isinstance(self.products, tuple) or not self.products:
            raise CatalogContractError("products must be a non-empty immutable tuple")
        by_sku: dict[str, CatalogProduct] = {}
        by_alias: dict[str, str] = {}
        sku_terms: set[str] = set()
        for product in self.products:
            if product.shop_id != shop_id:
                raise CatalogContractError("product belongs to another shop")
            if product.sku in by_sku:
                raise CatalogContractError("duplicate SKU")
            by_sku[product.sku] = product
            sku_terms.add(normalize_alias(product.sku))
        for product in self.products:
            for alias in product.alias_terms:
                if alias in sku_terms:
                    raise DuplicateAliasError("alias collides with an immutable SKU")
                owner = by_alias.get(alias)
                if owner is not None and owner != product.sku:
                    raise DuplicateAliasError(f"duplicate alias {alias!r}")
                by_alias[alias] = product.sku
        object.__setattr__(self, "shop_id", shop_id)
        object.__setattr__(self, "_by_sku", by_sku)
        object.__setattr__(self, "_by_alias", by_alias)

    def resolve(self, value: object) -> CatalogProduct:
        return resolve_product(self.products, value)

    def alias_items(self) -> tuple[dict, ...]:
        return tuple({**keys.alias(self.shop_id, alias), "sku": sku, "normalized_alias": alias}
                     for alias, sku in sorted(self._by_alias.items()))


def resolve_product(products: tuple[CatalogProduct, ...], value: object) -> CatalogProduct:
    """Resolve an exact immutable SKU or one normalized alias; never guess."""
    if not isinstance(value, str) or not value.strip():
        raise UnknownProductError("product identifier is required")
    exact_sku = [product for product in products if product.sku == value]
    if len(exact_sku) == 1:
        return exact_sku[0]
    candidates = {product.sku: product for product in products if normalize_alias(value) in product.alias_terms}
    if not candidates:
        raise UnknownProductError("unknown product")
    if len(candidates) != 1:
        raise AmbiguousProductError("ambiguous product")
    return next(iter(candidates.values()))
