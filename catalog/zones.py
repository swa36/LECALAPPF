"""Зоны оклейки из 1С: справочник и список зон товара."""
from catalog.models import Zone
from vehicles.slugs import unique_slug


def _upsert(record: dict) -> Zone:
    values = {"name": record["name"], "order": int(record.get("order") or 1000)}
    zone = Zone.objects.filter(uuid_1C=record["id"]).first()
    if zone is None:
        return Zone.objects.create(uuid_1C=record["id"], slug=unique_slug(Zone, record["name"]), **values)
    if (zone.name, zone.order) != (values["name"], values["order"]):
        Zone.objects.filter(pk=zone.pk).update(**values)
    return zone


def sync_zones(records: list[dict]) -> int:
    """Создаёт и обновляет зоны; пустой ответ ничего не удаляет."""
    for record in records:
        _upsert(record)
    return len(records)


def set_product_zones(product, zones: list[dict]) -> None:
    product.zones.set([_upsert(record) for record in zones])
