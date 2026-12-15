"""Машины для заглушки 1С: разбор наименований товаров и зоны оклейки из категорий."""
import hashlib
import re
import uuid
from dataclasses import dataclass, field
from datetime import date

from catalog.models import Category
from onec_stub import NS
from vehicles.naming import format_years, render_site_name

YEARS_RE = re.compile(r"^(FL\s+)?(\d{4})(?:\s*-\s*(\d{4})?)?$", re.IGNORECASE)
GROUP_RE = re.compile(r"\(([^()]*)\)")
ZONES_ROOT_PREFIX = "Готовые лекала"
LINK_PHOTOS = 2


@dataclass
class ParsedCar:
    make: str
    model: str
    generation: str
    year_from: int
    year_to: int
    in_production: bool
    prefix: str
    suffix: str
    template: str = field(default="")


def parse_car(name: str, make_hint: str | None) -> ParsedCar | None:
    """«Плёнка для оклейки фар BMW 5-series (VII) (FL 2020-2023)» → BMW / 5-series / VII рестайлинг / 2020–2023."""
    if not make_hint:
        return None
    found = re.search(r"(?<!\w)" + re.escape(make_hint) + r"(?!\w)", name, re.IGNORECASE)
    if not found:
        return None
    prefix, make, rest = name[:found.start()], found.group(0), name[found.end():]
    first_paren = rest.find("(")
    if first_paren < 0:
        return None
    model = rest[:first_paren].strip()
    groups_part = rest[first_paren:]
    last_paren = groups_part.rfind(")")
    suffix = groups_part[last_paren + 1:]
    groups = GROUP_RE.findall(groups_part[:last_paren + 1])

    generation, restyling, years, pieces = None, False, None, []
    for group in groups:
        text = group.strip()
        match = YEARS_RE.match(text)
        if match and years is None:
            restyling = bool(match.group(1))
            years = (int(match.group(2)), match.group(3), "-" in text)
            pieces.append("({years})")
        elif generation is None:
            generation = text
            pieces.append("({generation})")
        else:
            pieces.append(f"({text})")
    if years is None or not model:
        return None

    year_from, year_to_text, has_dash = years
    in_production = has_dash and not year_to_text
    year_to = int(year_to_text) if year_to_text else (date.today().year if in_production else year_from)
    generation = generation or ""
    if restyling:
        generation = f"{generation} рестайлинг".strip()
    template = prefix + "{make} {model} " + " ".join(pieces) + suffix
    return ParsedCar(make, model, generation, year_from, year_to, in_production, prefix, suffix, template)


def make_hint(product) -> str | None:
    category = product.category
    if category is None or category.level == 0:
        return None
    return category.parent.name if category.level >= 3 else category.name


def _version(owner_id: str, order: int) -> str:
    return hashlib.sha256(f"{owner_id}|{order}|v1".encode()).hexdigest()  # как в 1С: SHA-256 файла


def photo_descriptors(owner_id: str, count: int) -> list[dict]:
    return [{"file_uuid": str(uuid.uuid5(NS, f"{owner_id}|{order}")), "is_main": order == 1, "order": order,
             "version": _version(owner_id, order)} for order in range(1, count + 1)]


def link_has_photos(link_id: str) -> bool:
    return uuid.UUID(link_id).int % 2 == 0


def _generation_key(make: str, model: str, generation: str, year_from: int) -> str:
    return f"{make}|{model}|{generation}|{year_from}".lower()


_CANON = {"signature": None, "value": None}


def canonical_cars() -> dict:
    """Единые поля марок, моделей и поколений по всем товарам.

    Одно поколение встречается в разных наименованиях по-разному («Kia Rio» и
    «KIA RIO», «(2017-2020)» и «(2017-)»). Без сведения заглушка отдавала бы
    разные поля в разных товарах, и каждый импорт переписывал бы поколение.
    Написание марки и модели — из первого по id товара, годы — самые широкие.
    """
    from catalog.models import Product

    products = list(Product.objects.order_by("id").select_related("category__parent")
                    .only("id", "name", "category__level", "category__name", "category__parent__name"))
    signature = hash(tuple((p.id, p.name, p.category_id) for p in products))
    if _CANON["signature"] == signature:
        return _CANON["value"]
    makes, models, generations = {}, {}, {}
    for product in products:
        car = parse_car(product.name, make_hint(product))
        if car is None:
            continue
        makes.setdefault(car.make.lower(), car.make)
        models.setdefault((car.make.lower(), car.model.lower()), car.model)
        key = _generation_key(car.make, car.model, car.generation, car.year_from)
        known = generations.setdefault(key, {"generation": car.generation, "year_to": car.year_to,
                                             "in_production": car.in_production})
        known["year_to"] = max(known["year_to"], car.year_to)
        known["in_production"] = known["in_production"] or car.in_production
    _CANON.update(signature=signature, value={"makes": makes, "models": models, "generations": generations})
    return _CANON["value"]


def stub_applicability(product, canon: dict | None = None) -> tuple[str, list[dict]]:
    """(site_name_template, applicability) товара в формате ТЗ 1С 8.5."""
    car = parse_car(product.name, make_hint(product))
    if car is None:
        return "", []
    canon = canon or canonical_cars()
    key = _generation_key(car.make, car.model, car.generation, car.year_from)
    make = canon["makes"].get(car.make.lower(), car.make)
    model = canon["models"].get((car.make.lower(), car.model.lower()), car.model)
    known = canon["generations"].get(key, {"generation": car.generation, "year_to": car.year_to,
                                           "in_production": car.in_production})
    generation, year_to, in_production = known["generation"], known["year_to"], known["in_production"]
    generation_id = str(uuid.uuid5(NS, key))
    link_id = str(uuid.uuid5(NS, f"{product.uuid_1C}|{generation_id}"))
    photos = photo_descriptors(link_id, LINK_PHOTOS) if link_has_photos(link_id) else []
    entry = {
        "id": link_id, "generation_id": generation_id,
        "avito_make_id": None, "avito_model_id": None, "avito_generation_id": None,
        "make": make, "model": model, "generation": generation,
        "year_from": car.year_from, "year_to": year_to, "in_production": in_production,
        "years": format_years(car.year_from, year_to, in_production),
        "site_name": render_site_name(car.template, make=make, model=model, generation=generation,
                                      year_from=car.year_from, year_to=year_to, in_production=in_production),
        "has_images": bool(photos), "images": photos,
        "generation_images": photo_descriptors(generation_id, 1),
    }
    return car.template, [entry]


def _zones_root():
    return Category.objects.filter(level=0, name__startswith=ZONES_ROOT_PREFIX).first()


def _zone_name(name: str) -> str:
    name = re.sub(r"^Лекала\s+", "", name.strip())
    return name[:1].upper() + name[1:]


def stub_zones() -> list[dict]:
    root = _zones_root()
    if root is None:
        return []
    return [{"id": str(c.uuid_1C), "name": _zone_name(c.name), "order": position}
            for position, c in enumerate(root.get_children().order_by("name"), start=1)]


def product_zones(product, zones: list[dict]) -> list[dict]:
    """Зона товара — категория второго уровня под «Готовые лекала для оклейки»."""
    category = product.category
    if category is None or category.level < 1:
        return []
    zone_category = category if category.level == 1 else category.get_ancestors().filter(level=1).first()
    return [z for z in zones if zone_category and z["id"] == str(zone_category.uuid_1C)]
