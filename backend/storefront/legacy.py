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


def legacy_target(slug_path, categories):
    if not re.fullmatch(r"[a-z0-9_-]+(?:/[a-z0-9_-]+)*", slug_path):
        return None
    if not slug_path.rsplit("/", 1)[-1].isdigit():
        if "_" not in slug_path:
            return None
        # В старых путях слова разделены подчёркиваниями, иногда на конце есть лишнее.
        new = "/".join(part.strip("_").replace("_", "-") for part in slug_path.split("/"))
        return next((node["path"] for node in categories if node["slug_path"] == new), None)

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
    exact = [link for link in links if link.site_name == name]
    if len(exact) == 1:
        return link_path(exact[0])
    # Если комплект подходит к нескольким машинам, показываем выбор, не угадываем кузов.
    return link_path(links[0]) if len(links) == 1 else product_path(product)
