import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal, DecimalException, InvalidOperation
from typing import TypedDict

from django.core.cache import cache

from .clients import DeliveryUnavailable, apiship_request, response_rows
from .models import DeliverySettings, allowed_providers
from .parcel import order_parcel


PROVIDER_NAMES = {"cdek": "СДЭК", "rupost": "Почта России", "dellin": "Деловые линии", "dpd": "DPD"}
KOPECK = Decimal("0.01")
TARIFFS_CACHE_TTL = 600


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
    """Стоимость доставки без страховки и наложки.

    Страховой сбор не показываем: ApiShip отдаёт его равным всей объявленной стоимости
    (заказ на 3000 ₽ → +3000 ₽ к доставке), а наложенного платежа у нас нет. Цена на сайте
    справочная — доставку покупатель оплачивает при получении.
    """
    price = _money(row.get("deliveryCost"))
    if price is None:
        return None
    try:
        if row.get("feesIncluded") is True:
            for name in ("insuranceFee", "cashServiceFee"):
                price -= _money(row.get(name)) or Decimal(0)
        if price < 0:
            return None
        return price.quantize(KOPECK, rounding=ROUND_HALF_UP)
    except DecimalException:
        return None


def _nonnegative_int(value) -> int | None:
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 16:
        value = int(value)
    return value if type(value) is int and value >= 0 else None


def _point_ids(row: dict) -> set[int] | None:
    """Пункты, к которым относится строка тарифа; None — ко всем."""
    ids = row.get("pointIds")
    if not isinstance(ids, list):
        return None
    return {value for value in map(_nonnegative_int, ids) if value is not None}


def _merge(first: Tariff, other: Tariff) -> Tariff | None:
    """Одна и та же служба и тариф несколькими строками (СДЭК — по группам пунктов):
    берём минимальную цену и общий разброс сроков. Разные службы с одним ID — не сливаем."""
    if (first["provider"], first["name"]) != (other["provider"], other["name"]):
        return None
    mins = [value for value in (first["days_min"], other["days_min"]) if value is not None]
    maxs = [value for value in (first["days_max"], other["days_max"]) if value is not None]
    return {
        **first, "price": min(first["price"], other["price"]),
        "days_min": min(mins) if mins else None, "days_max": max(maxs) if maxs else None,
    }


def _request_cache_key(
    sender: dict, destination: dict, pickup_point: bool, parcel: dict, allowed, declared_value: Decimal,
) -> str:
    raw = json.dumps(
        [sender, destination, pickup_point, parcel, sorted(allowed), str(declared_value)],
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    return "delivery:tariffs:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _request(destination: dict, pickup_point: bool, item_count: int, declared_value: Decimal, allowed) -> list:
    sender = DeliverySettings.load().sender()
    parcel = order_parcel(item_count)
    cache_key = _request_cache_key(sender, destination, pickup_point, parcel, allowed, declared_value)
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    data = apiship_request("post", "calculator", json={
        "from": sender,
        "providerKeys": list(allowed),
        "to": destination,
        "places": [parcel],
        # Оставляем время на получение ответа после расчёта у перевозчиков.
        "timeout": 8000,
        "assessedCost": float(declared_value),
        "codCost": 0,
        # Сборы (страховка, наложка) в цену не включаем — см. _price.
        "includeFees": False,
    })
    providers = data.get("deliveryToPoint" if pickup_point else "deliveryToDoor", [])
    if not isinstance(providers, list):
        raise DeliveryUnavailable
    cache.set(cache_key, providers, timeout=TARIFFS_CACHE_TTL)
    return providers


def _tariffs(providers: list, allowed, pickup_point: bool, point_id: int | None = None) -> list[Tariff]:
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
            points = _point_ids(row)
            if point_id is not None and points is not None and point_id not in points:
                continue
            name = row.get("tariffName")
            tariff = Tariff(
                id=tariff_id, provider=key, provider_name=provider_name,
                name=name if isinstance(name, str) and name else f"Тариф №{tariff_id}",
                price=price, days_min=_nonnegative_int(row.get("daysMin")),
                days_max=_nonnegative_int(row.get("daysMax")), to_point=pickup_point,
            )
            if tariff_id in tariffs:
                # Заказ хранит только ID тарифа, поэтому разные тарифы с одним ID неоднозначны.
                merged = _merge(tariffs[tariff_id], tariff)
                if merged is None:
                    conflicting_ids.add(tariff_id)
                else:
                    tariffs[tariff_id] = merged
            else:
                tariffs[tariff_id] = tariff

    return sorted(
        (tariff for tariff_id, tariff in tariffs.items() if tariff_id not in conflicting_ids),
        key=lambda tariff: (tariff["price"], tariff["id"]),
    )


def calculate(
    destination: dict, pickup_point: bool, item_count: int, declared_value: Decimal, *, wholesale: bool = False,
) -> list[Tariff]:
    """Тарифы для выбора на сайте. До пункта выдачи у тарифа — минимальная цена по пунктам города.

    destination — получатель ApiShip (см. destination.apiship_destination).
    """
    # Службы, способы и скрытые тарифы задаются в админке («Транспортные компании»).
    allowed = allowed_providers(to_point=pickup_point, wholesale=wholesale)
    if not allowed:
        return []
    return _tariffs(_request(destination, pickup_point, item_count, declared_value, allowed), allowed, pickup_point)


def find_tariff(
    destination: dict, pickup_point: bool, item_count: int, declared_value: Decimal, tariff_id: int,
    *, wholesale: bool = False, point_id: int | None = None,
) -> Tariff | None:
    """Тариф для заказа; с point_id — цена и сроки именно до этого пункта выдачи."""
    allowed = allowed_providers(to_point=pickup_point, wholesale=wholesale)
    if not allowed:
        return None
    providers = _request(destination, pickup_point, item_count, declared_value, allowed)
    for for_point in ((point_id, None) if point_id is not None else (None,)):
        found = next((tariff for tariff in _tariffs(providers, allowed, pickup_point, for_point)
                      if tariff["id"] == tariff_id), None)
        if found is not None:
            return found
    return None
