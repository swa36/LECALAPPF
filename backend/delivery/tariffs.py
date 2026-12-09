from decimal import ROUND_HALF_UP, Decimal, DecimalException, InvalidOperation
from typing import TypedDict

from .clients import DeliveryUnavailable, apiship_request, response_rows
from .models import DeliverySettings, allowed_providers
from .parcel import order_parcel


PROVIDER_NAMES = {"cdek": "СДЭК", "rupost": "Почта России", "dellin": "Деловые линии", "dpd": "DPD"}
KOPECK = Decimal("0.01")


class Tariff(TypedDict):
    id: int
    provider: str
    provider_name: str
    name: str
    price: Decimal
    days_min: int | None
    days_max: int | None
    to_point: bool


def _money(value) -> Decimal | None:
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number >= 0 else None


def _price(row: dict) -> Decimal | None:
    price = _money(row.get("deliveryCost"))
    if price is None:
        return None
    try:
        if row.get("feesIncluded") is False:
            for name in ("insuranceFee", "cashServiceFee"):
                price += _money(row.get(name)) or Decimal(0)
        return price.quantize(KOPECK, rounding=ROUND_HALF_UP)
    except DecimalException:
        return None


def _nonnegative_int(value) -> int | None:
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 16:
        value = int(value)
    return value if type(value) is int and value >= 0 else None


def calculate(
    city_guid: str, pickup_point: bool, item_count: int, declared_value: Decimal, *, wholesale: bool = False,
) -> list[Tariff]:
    # Службы, способы и скрытые тарифы задаются в админке («Транспортные компании»).
    allowed = allowed_providers(to_point=pickup_point, wholesale=wholesale)
    if not allowed:
        return []
    data = apiship_request("post", "calculator", json={
        "from": DeliverySettings.load().sender(),
        "providerKeys": list(allowed),
        "to": {"countryCode": "RU", "cityGuid": city_guid},
        "places": [order_parcel(item_count)],
        # Оставляем время на получение ответа после расчёта у перевозчиков.
        "timeout": 8000,
        "assessedCost": float(declared_value),
        "codCost": 0,
        "includeFees": True,
    })
    group = "deliveryToPoint" if pickup_point else "deliveryToDoor"
    providers = data.get(group, [])
    if not isinstance(providers, list):
        raise DeliveryUnavailable

    tariffs: dict[int, Tariff] = {}
    conflicting_ids = set()
    for provider in response_rows(providers):
        key = provider.get("providerKey")
        if not isinstance(key, str) or key not in allowed:
            continue
        provider_name = provider.get("providerName")
        if not isinstance(provider_name, str) or not provider_name:
            provider_name = PROVIDER_NAMES.get(key, key)
        for row in response_rows(provider.get("tariffs")):
            tariff_id = _nonnegative_int(row.get("tariffId"))
            price = _price(row)
            if not tariff_id or price is None or tariff_id in allowed[key]:
                continue
            name = row.get("tariffName")
            tariff = Tariff(
                id=tariff_id, provider=key, provider_name=provider_name,
                name=name if isinstance(name, str) and name else f"Тариф №{tariff_id}",
                price=price, days_min=_nonnegative_int(row.get("daysMin")),
                days_max=_nonnegative_int(row.get("daysMax")), to_point=pickup_point,
            )
            # Заказ хранит только ID тарифа, поэтому разные варианты с одним ID неоднозначны.
            if tariffs.setdefault(tariff_id, tariff) != tariff:
                conflicting_ids.add(tariff_id)

    return sorted(
        (tariff for tariff_id, tariff in tariffs.items() if tariff_id not in conflicting_ids),
        key=lambda tariff: (tariff["price"], tariff["id"]),
    )


def find_tariff(
    city_guid: str, pickup_point: bool, item_count: int, declared_value: Decimal, tariff_id: int,
    *, wholesale: bool = False,
) -> Tariff | None:
    return next(
        (tariff for tariff in calculate(city_guid, pickup_point, item_count, declared_value, wholesale=wholesale)
         if tariff["id"] == tariff_id),
        None,
    )
