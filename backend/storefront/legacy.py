"""Переезд с Битрикса. Публичный запрос никогда не обращается к старому сайту."""
import json
import re
from functools import lru_cache

from django.conf import settings
from django.db.models import Q

from storefront.paths import link_path, product_path
from storefront.visibility import visible_products


@lru_cache(maxsize=1)
def _read_catalog(path, modified_ns):
    return json.loads(path.read_text(encoding="utf-8"))["products"]


# Разделы Битрикса, чьё название в 1С другое (сравнение — после _section_key).
_SECTION_ALIASES = {"aitoseresaito": "aito"}


def _section_key(slug_path):
    """Код раздела без суффикса повтора Битрикса («audi_12») и без разделителей слов:
    в 1С «фар/фонарей» дало farfonarey, в Битриксе — far_fonarey."""
    parts = []
    for part in slug_path.split("/"):
        key = re.sub(r"[-_]", "", re.sub(r"_\d+$", "", part))
        parts.append(_SECTION_ALIASES.get(key, key))
    return "/".join(parts)


def _section_target(slug_path, categories):
    new = "/".join(part.strip("_").replace("_", "-") for part in slug_path.split("/"))
    exact = next((node["path"] for node in categories if node["slug_path"] == new), None)
    if exact:
        return exact
    key = _section_key(slug_path)
    matches = [node["path"] for node in categories if _section_key(node["slug_path"]) == key]
    return matches[0] if len(matches) == 1 else None


def legacy_target(slug_path, categories):
    if not re.fullmatch(r"[a-z0-9_-]+(?:/[a-z0-9_-]+)*", slug_path):
        return None
    if not slug_path.rsplit("/", 1)[-1].isdigit():
        if "_" not in slug_path:
            return None
        # В старых путях слова разделены подчёркиваниями, иногда на конце есть лишнее.
        return _section_target(slug_path, categories)
    return _product_target(slug_path) or _missing_product_target(slug_path, categories)


def _missing_product_target(slug_path, categories):
    """Товара больше нет или он не определяется однозначно: раздел его марки, иначе раздел вида лекал.
    Выше не поднимаемся: общий каталог вместо товара поисковик сочтёт несуществующей страницей."""
    if "_" not in slug_path:
        return None
    parts = slug_path.split("/")[:-1]
    for section in (parts, parts[:-1]):
        target = _section_target("/".join(section), categories) if section else None
        if target:
            return target
    return None


def _product_target(slug_path):
    path = settings.LEGACY_CATALOG
    try:
        name = _read_catalog(path, path.stat().st_mtime_ns).get(slug_path)
    except FileNotFoundError:
        return None
    if not name:
        return None
    # Битрикс использовал собственные номера. Совпадение должно быть однозначным.
    matches = list(visible_products().filter(
        Q(name=name) | Q(applicability__site_name=name), slug__isnull=False,
    ).exclude(slug="").order_by().distinct()[:2])
    if len(matches) != 1:
        return None
    product = matches[0]
    links = list(product.applicability.select_related("generation__car_model__make"))
    if not links:
        return product_path(product)
    # Комплект на несколько поколений: страница выбора закрыта от индексации, поэтому ведём
    # на страницу товара у самого раннего поколения — на ней есть остальные машины.
    exact = [link for link in links if link.site_name == name] or links
    return link_path(min(exact, key=lambda link: (link.generation.year_from, link.generation.pk)))
