"""Машины и зоны товаров, пока их не заполнила 1С: подбор по наименованию и папкам каталога.

Машины подбираются по каталогу Авито (`vehicles.avito_catalog`), из которого их берёт и 1С,
поэтому марки, модели и поколения совпадут по кодам Авито. Связки помечаются
`Applicability.SOURCE_AVITO`; обмен с 1С заменяет их, как только 1С пришлёт машины товара
(`vehicles.sync.sync_applicability`). Зоны ставятся только товарам без зон; непустой список
зон из 1С их заменяет (`catalog.zones.set_product_zones`).
"""
import uuid
from dataclasses import dataclass, field

from django.db import connection, transaction

from catalog.models import Zone
from vehicles.models import Applicability, CarModel, Generation, Make
from vehicles.naming import format_years
from vehicles.slugs import unique_slug
from vehicles.sync import VEHICLES_LOCK_KEY

NAMESPACE = uuid.UUID("0b6f5d1e-7c41-4f0a-a3a5-5e1d2c9b8a70")

READY_ROOT = "Готовые лекала"
GLASS_ROOT = "Защитное стекло"
# Папка второго уровня «Готовых лекал» → (зона на сайте, порядок). Названия — из дополнения
# к ТЗ 1С (docs/1c-tz-zones.md, раздел 5): по ним 1С потом заберёт зоны себе.
ZONE_FOLDERS = {
    "лекала для фар/фонарей автомобиля": ("Фары и фонари", 10),
    "лекала для зеркал заднего вида": ("Зеркала заднего вида", 20),
    "лекала для стоек лобового стекла": ("Стойки лобового стекла", 30),
    "лекала полосы над лобовым стеклом": ("Полоса над лобовым стеклом", 40),
    "лекала для стоек дверей автомобиля": ("Стойки дверей", 50),
    "лекала для кромки дверей": ("Кромки дверей", 60),
    "лекала внутренних порогов автомобиля": ("Внутренние пороги", 70),
    "лекала под ручками/ручек автомобиля": ("Ручки и зоны под ручками", 80),
    "лекала уголки на передние крылья": ("Уголки передних крыльев", 90),
    "лекала зоны погрузки заднего бампера": ("Зона погрузки заднего бампера", 100),
    "лекала лючка бензобака и зарядки": ("Лючок бензобака и зарядки", 110),
    "лекала для датчиков парковки": ("Датчики парковки", 120),
    "лекала для камер кругового обзора": ("Камеры кругового обзора", 130),
    "лекала для салона автомобиля": ("Салон", 140),
    "лекала для экранов мультимедиа, приборных панелей, климат-контроля": (
        "Экраны мультимедиа и приборные панели", 150),
    "антигравийные защитные пленки": ("Антигравийные плёнки", 160),
}
SCREENS_ZONE = ZONE_FOLDERS["лекала для экранов мультимедиа, приборных панелей, климат-контроля"]


def _chain(category):
    """Папки от корня до папки товара."""
    chain = []
    while category is not None:
        chain.append(category)
        category = category.parent
    return list(reversed(chain))


def make_folder(product) -> str | None:
    """Папка марки: «Готовые лекала / Лекала для фар / KIA» → KIA, «Защитное стекло… / KIA» → KIA."""
    chain = _chain(product.category)
    if len(chain) < 2:
        return None
    if chain[0].name.startswith(READY_ROOT):
        return chain[2].name if len(chain) >= 3 else None
    return chain[1].name


def zone_for(product) -> tuple[str, int] | None:
    chain = _chain(product.category)
    if not chain:
        return None
    if chain[0].name.startswith(GLASS_ROOT):
        return SCREENS_ZONE
    if chain[0].name.startswith(READY_ROOT) and len(chain) >= 2:
        return ZONE_FOLDERS.get(" ".join(chain[1].name.lower().split()))
    return None


@dataclass
class LinkResult:
    created: int = 0
    deleted: int = 0
    skipped: bool = False


def _make(match) -> Make:
    make = Make.objects.filter(avito_id=match.make.avito_id).first()
    if make is None:
        make = Make.objects.create(name=match.make.name, avito_id=match.make.avito_id,
                                   slug=unique_slug(Make, match.make.name))
    return make


def _car_model(match, make: Make) -> CarModel:
    car_model = CarModel.objects.filter(avito_id=match.model.avito_id).first()
    if car_model is None:
        car_model = CarModel.objects.create(make=make, name=match.model.name, avito_id=match.model.avito_id,
                                            slug=unique_slug(CarModel, match.model.name, make=make))
    return car_model


def generation_for(match) -> Generation:
    """Поколение по коду Авито; новое — с теми же полями, что пришлёт 1С."""
    generation = Generation.objects.filter(avito_id=match.generation.avito_id).first()
    if generation is not None:
        return generation
    car_model = _car_model(match, _make(match))
    gen = match.generation
    return Generation.objects.create(
        uuid_1C=uuid.uuid5(NAMESPACE, f"generation|{gen.avito_id}"), car_model=car_model, name=gen.label,
        avito_id=gen.avito_id, year_from=gen.year_from, year_to=gen.year_to, in_production=False,
        years=format_years(gen.year_from, gen.year_to, False),
        slug=unique_slug(Generation, gen.label or str(gen.year_from), car_model=car_model),
    )


def apply_links(product, matches: list) -> LinkResult:
    """Ставит товару связки по подбору; товары с машинами из 1С не трогает."""
    result = LinkResult()
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [VEHICLES_LOCK_KEY])
        if product.applicability.filter(source=Applicability.SOURCE_1C).exists():
            result.skipped = True
            return result
        wanted = {generation.pk: generation for generation in map(generation_for, matches)}
        stale = product.applicability.filter(source=Applicability.SOURCE_AVITO).exclude(generation_id__in=wanted)
        result.deleted = stale.count()
        stale.delete()
        present = set(product.applicability.values_list("generation_id", flat=True))
        for generation in wanted.values():
            if generation.pk in present:
                continue
            Applicability.objects.create(
                uuid_1C=uuid.uuid5(NAMESPACE, f"link|{product.uuid_1C}|{generation.avito_id}"),
                product=product, generation=generation, site_name=product.name,
                source=Applicability.SOURCE_AVITO,
            )
            result.created += 1
    return result


def zone_by_name(name: str, order: int) -> Zone:
    zone = Zone.objects.filter(name__iexact=name).first()
    if zone is None:
        zone = Zone.objects.create(uuid_1C=uuid.uuid5(NAMESPACE, f"zone|{name}"), name=name, order=order,
                                   slug=unique_slug(Zone, name))
    return zone
