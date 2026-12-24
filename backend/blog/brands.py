"""Каталог 1С глазами статьи: марка товара по его разделу и виды лекал.

Внутри вида лекал («Лекала для салона») лежат подразделы марок («BMW»), иногда с подразделами моделей
(«BMW / X5»). У части товаров — кромка дверей, датчики, камеры «на всю марку» — нет связок с поколениями,
и марку подсказывает только раздел.
"""

from collections import Counter

from django.db.models import Count
from django.utils.text import slugify

from catalog.models import Category
from storefront.visibility import hidden_category_ids, visible_products
from vehicles.models import Make
from vehicles.slugs import transliterate

# Как марку пишут разделы 1С → как она называется в справочнике машин.
ALIASES = {
    "lada": "vaz-lada",
    "lada-vaz": "vaz-lada",
    "lixiang": "li-auto",
    "lynk-and-co": "lynk-co",
    "great-waii": "great-wall",
}


def _key(name):
    key = slugify(transliterate(name))
    return ALIASES.get(key, key)


def _makes():
    return {_key(name): pk for pk, name in Make.objects.order_by().values_list("pk", "name")}


def product_make_id(product):
    """Марка по разделу товара: ближайший к товару раздел с именем марки."""
    if product.category is None:
        return None
    makes = _makes()
    names = product.category.get_ancestors(include_self=True, ascending=True).values_list("name", flat=True)
    return next((makes[key] for key in map(_key, names) if key in makes), None)


def category_makes():
    """{id раздела: id марки} для разделов марок и всего, что в них лежит."""
    makes = _makes()
    result = {}
    # Родители в обходе дерева идут раньше детей.
    for pk, parent_id, name in Category.objects.order_by("tree_id", "lft").values_list("pk", "parent_id", "name"):
        make = makes.get(_key(name), result.get(parent_id))
        if make:
            result[pk] = make
    return result


def pattern_kinds():
    """Виды лекал с товарами: разделы внутри корня, либо сам корень, если в нём сразу лежат марки."""
    makes, hidden = _makes(), hidden_category_ids()
    categories = list(Category.objects.exclude(pk__in=hidden).order_by("tree_id", "lft"))
    counts = Counter(dict(
        visible_products().exclude(category=None).order_by().values_list("category").annotate(Count("pk")),
    ))
    children = {}
    for category in reversed(categories):
        if category.parent_id:
            counts[category.parent_id] += counts[category.pk]
            children.setdefault(category.parent_id, []).append(category)
    result = []
    for root in (category for category in categories if category.parent_id is None):
        inner = children.get(root.pk, [])[::-1]
        own = not inner or any(_key(category.name) in makes for category in inner)
        result.extend(kind for kind in ([root] if own else inner) if counts[kind.pk])
    return result
