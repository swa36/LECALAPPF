"""Видео и файлы инструкций для карточек списков (каталог, подбор по авто, поиск).

Окно просмотра фото в карточке такое же, как на странице товара: вкладки «Видео» и «Файлы».
На страницу — три запроса при любом числе товаров и разделов: предки разделов, файлы, ссылки на видео.
"""

from functools import reduce
from operator import or_

from django.db.models import Q

from catalog.models import Category, ValueAdditionalAttributes
from storefront.documents import category_documents, documents_by_category
from storefront.video import product_videos

EMPTY = {"videos": [], "documents": []}


def _paths(categories) -> dict[int, list]:
    """{id раздела: путь от корня до раздела}. Разделы — с полями дерева (select_related)."""
    if not categories:
        return {}
    condition = reduce(or_, (
        Q(tree_id=item.tree_id, lft__lte=item.lft, rght__gte=item.rght) for item in categories
    ))
    ancestors = list(Category.objects.filter(condition).order_by("tree_id", "lft"))
    return {
        item.pk: [
            ancestor for ancestor in ancestors
            if ancestor.tree_id == item.tree_id and ancestor.lft <= item.lft and ancestor.rght >= item.rght
        ]
        for item in categories
    }


def card_media(products) -> dict[int, dict]:
    """{id товара: {"videos": [...], "documents": [...]}} для товаров одной страницы списка."""
    products = list(products)
    categories = list({product.category_id: product.category for product in products if product.category_id}.values())
    paths = _paths(categories)
    documents = documents_by_category({ancestor for path in paths.values() for ancestor in path})

    urls = {}
    rows = (
        ValueAdditionalAttributes.objects
        .filter(product__in=products, attribute_name__name_attribute="URL")
        .order_by("pk")
        .values_list("product_id", "value_attribute")
    )
    for product_id, value in rows:
        if value.strip():
            urls.setdefault(product_id, []).append(value.strip())

    by_category = {}
    result = {}
    for product in products:
        path = paths.get(product.category_id, [])
        if product.category_id not in by_category:
            by_category[product.category_id] = category_documents(path, documents)
        result[product.pk] = {
            "videos": product_videos(urls.get(product.pk, []), path),
            "documents": by_category[product.category_id],
        }
    return result
