from decimal import Decimal

from catalog.models import Prices
from shop.models import PRICE_TYPES


def price_field(user) -> str:
    customer = getattr(user, "customer", None) if user.is_authenticated else None
    if customer is not None and customer.type_price in PRICE_TYPES:
        return customer.type_price
    return "retail_price"


def is_wholesale(user) -> bool:
    """Оптовик — покупатель с любым оптовым типом цены."""
    return price_field(user) != "retail_price"


def unit_price(prices: Prices, field: str) -> Decimal:
    return Decimal(getattr(prices, field)) or Decimal(prices.retail_price)
