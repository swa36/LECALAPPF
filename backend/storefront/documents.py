"""Файлы инструкций на странице товара: из ближайшего раздела, у которого они есть."""

import os

from catalog.models import CategoryDocument


def _document_data(document) -> dict | None:
    storage = document.file.storage
    if not document.file or not storage.exists(document.file.name):
        return None
    try:
        size = document.file.size
    except OSError:
        size = None
    ext = os.path.splitext(document.file.name)[1].lstrip(".").lower()
    return {"name": document.title, "url": document.file.url, "ext": ext, "size": size}


def category_documents(categories) -> list[dict]:
    """categories — путь от корня до раздела товара. Файлы разных уровней не смешиваются:
    берём все файлы первого раздела (от товара к корню), у которого есть хоть один файл на диске.
    Один запрос на любую глубину дерева."""
    by_category = {}
    for document in CategoryDocument.objects.filter(category__in=categories).order_by("order", "pk"):
        by_category.setdefault(document.category_id, []).append(document)
    for category in reversed(categories):
        documents = [data for data in map(_document_data, by_category.get(category.pk, [])) if data]
        if documents:
            return documents
    return []
