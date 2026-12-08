"""Разбор применяемости товара из ответа 1С `products` (ТЗ 1С, разделы 7 и 8.5)."""
import uuid
from dataclasses import dataclass, field

from django.db import transaction

from vehicles.models import Applicability, CarModel, Generation, Make
from vehicles.naming import format_years, render_site_name
from vehicles.slugs import unique_slug

REQUIRED_KEYS = ("id", "generation_id", "make", "model", "year_from", "year_to")


@dataclass
class SyncResult:
    created: int = 0
    updated: int = 0
    deleted: int = 0
    skipped: int = 0
    generations: list = field(default_factory=list)


def _assign(obj, values: dict) -> bool:
    """Ставит поля и возвращает True, если что-то изменилось."""
    changed = False
    for name, value in values.items():
        if getattr(obj, name) != value:
            setattr(obj, name, value)
            changed = True
    return changed


def _match_by_avito_or_name(queryset, avito_id, name):
    if avito_id:
        found = queryset.filter(avito_id=avito_id).first()
    else:
        found = queryset.filter(avito_id__isnull=True, name__iexact=name).first()
    return found


def _get_make(entry) -> tuple[Make, bool]:
    avito_id, name = entry.get("avito_make_id"), entry["make"]
    make = _match_by_avito_or_name(Make.objects.all(), avito_id, name)
    if make is None:
        return Make.objects.create(name=name, avito_id=avito_id, slug=unique_slug(Make, name)), True
    if _assign(make, {"name": name}):
        make.save(update_fields=["name"])
        return make, True
    return make, False


def _get_car_model(entry, make: Make) -> tuple[CarModel, bool]:
    avito_id, name = entry.get("avito_model_id"), entry["model"]
    queryset = CarModel.objects.all() if avito_id else CarModel.objects.filter(make=make)
    car_model = _match_by_avito_or_name(queryset, avito_id, name)
    if car_model is None:
        car_model = CarModel.objects.create(
            make=make, name=name, avito_id=avito_id, slug=unique_slug(CarModel, name, make=make),
        )
        return car_model, True
    if _assign(car_model, {"name": name, "make": make}):
        car_model.save(update_fields=["name", "make"])
        return car_model, True
    return car_model, False


def _get_generation(entry, car_model: CarModel) -> tuple[Generation, bool]:
    in_production = bool(entry.get("in_production"))
    values = {
        "car_model": car_model,
        "name": entry.get("generation") or "",
        "avito_id": entry.get("avito_generation_id"),
        "year_from": int(entry["year_from"]),
        "year_to": int(entry["year_to"]),
        "in_production": in_production,
        "years": entry.get("years") or format_years(int(entry["year_from"]), int(entry["year_to"]), in_production),
    }
    generation = Generation.objects.filter(uuid_1C=entry["generation_id"]).first()
    if generation is None:
        slug = unique_slug(Generation, values["name"] or str(values["year_from"]), car_model=car_model)
        return Generation.objects.create(uuid_1C=entry["generation_id"], slug=slug, **values), True
    if _assign(generation, values):
        generation.save()
        return generation, True
    return generation, False


def _check_site_name(product, entry, generation: Generation) -> None:
    if not product.site_name_template:
        return
    expected = render_site_name(
        product.site_name_template, make=entry["make"], model=entry["model"], generation=generation.name,
        year_from=generation.year_from, year_to=generation.year_to, in_production=generation.in_production,
    )
    if expected != entry.get("site_name"):
        print(f"{product.article_1C}: site_name из 1С «{entry.get('site_name')}» "
              f"не совпадает с шаблоном «{expected}»")


def _is_valid(entry) -> bool:
    if any(entry.get(key) in (None, "") for key in REQUIRED_KEYS):
        return False
    try:
        int(entry["year_from"]), int(entry["year_to"])
    except (TypeError, ValueError):
        return False
    return True


def sync_applicability(product, items: list[dict]) -> SyncResult:
    """Приводит связки товара к списку `applicability` из 1С."""
    result = SyncResult()
    seen = set()
    with transaction.atomic():
        for entry in items:
            if not _is_valid(entry):
                result.skipped += 1
                print(f"{product.article_1C}: пропущена связка без обязательных полей: {entry}")
                continue
            make, make_changed = _get_make(entry)
            car_model, model_changed = _get_car_model(entry, make)
            generation, generation_changed = _get_generation(entry, car_model)
            _check_site_name(product, entry, generation)

            site_name = entry.get("site_name") or product.name
            link = (Applicability.objects.filter(uuid_1C=entry["id"]).first()
                    or Applicability.objects.filter(product=product, generation=generation).first())
            if link is None:
                link = Applicability.objects.create(
                    uuid_1C=entry["id"], product=product, generation=generation, site_name=site_name,
                )
                result.created += 1
            else:
                link_changed = _assign(link, {
                    "uuid_1C": uuid.UUID(str(entry["id"])),
                    "product": product, "generation": generation, "site_name": site_name,
                })
                if link_changed:
                    link.save()
                if link_changed or make_changed or model_changed or generation_changed:
                    result.updated += 1
            seen.add(link.pk)
            if generation not in result.generations:
                result.generations.append(generation)

        stale = product.applicability.exclude(pk__in=seen)
        result.deleted = stale.count()
        stale.delete()
    return result
