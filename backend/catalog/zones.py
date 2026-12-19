"""Зоны оклейки из 1С: справочник и список зон товара."""
import uuid

from catalog.models import Zone
from vehicles.slugs import unique_slug


def _upsert(record: dict) -> Zone:
    values = {"name": record["name"], "order": int(record.get("order") or 1000)}
    zone = Zone.objects.filter(uuid_1C=record["id"]).first()
    if zone is None:
        # Зона, заведённая по папкам каталога, переходит к 1С по названию: фильтр на сайте тот же.
        zone = Zone.objects.filter(name__iexact=record["name"].strip()).first()
        if zone is not None:
            Zone.objects.filter(pk=zone.pk).update(uuid_1C=record["id"], **values)
            return zone
    if zone is None:
        return Zone.objects.create(uuid_1C=record["id"], slug=unique_slug(Zone, record["name"]), **values)
    if (zone.name, zone.order) != (values["name"], values["order"]):
        Zone.objects.filter(pk=zone.pk).update(**values)
    return zone


def _is_valid(record: dict) -> bool:
    try:
        uuid.UUID(str(record.get("id")))
    except ValueError:
        return False
    return bool(record.get("name"))


def sync_zones(records: list[dict]) -> int:
    """Создаёт и обновляет зоны; неполные записи пропускает, пустой ответ ничего не удаляет."""
    valid = [record for record in records if _is_valid(record)]
    if len(valid) != len(records):
        print(f"Зоны оклейки: пропущено неполных записей {len(records) - len(valid)}")
    for record in valid:
        _upsert(record)
    return len(valid)


def set_product_zones(product, zones: list[dict]) -> None:
    """Непустой список из 1С заменяет зоны товара; пустой ничего не трогает.

    Пока 1С не заполнила зоны, у товаров остаются зоны, поставленные по папкам каталога
    (`manage.py prefill_vehicles`).
    """
    valid = [record for record in zones if _is_valid(record)]
    if not valid:
        return
    product.zones.set([_upsert(record) for record in valid])
