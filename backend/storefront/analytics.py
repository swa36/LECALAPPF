"""Раздел каталога для электронной коммерции Яндекс Метрики.

Метрика делит категорию товара на уровни по «/» и учитывает не больше пяти уровней,
поэтому «/» внутри названия раздела заменяется дефисом.
"""
from collections.abc import Iterable

from catalog.models import Category


METRIKA_CATEGORY_LEVELS = 5


def analytics_category(ancestors: Iterable[Category]) -> str:
    """Путь от корня каталога до раздела товара включительно: «Готовые лекала/Лекала порогов/AUDI»."""
    names = (" ".join(node.name.replace("/", "-").split()) for node in ancestors)
    return "/".join([name for name in names if name][:METRIKA_CATEGORY_LEVELS])


def analytics_categories(category_ids: Iterable[int | None]) -> dict[int, str]:
    """Пути для нескольких разделов сразу — одним запросом на любую глубину дерева."""
    ids = {pk for pk in category_ids if pk is not None}
    if not ids:
        return {}
    nodes = Category.objects.get_queryset_ancestors(
        Category.objects.filter(pk__in=ids), include_self=True,
    ).only("pk", "name", "parent_id")
    by_id = {node.pk: node for node in nodes}
    paths = {}
    for pk in ids:
        chain = []
        node = by_id.get(pk)
        while node is not None:
            chain.append(node)
            node = by_id.get(node.parent_id)
        paths[pk] = analytics_category(reversed(chain))
    return paths
