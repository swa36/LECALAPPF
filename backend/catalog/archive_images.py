"""Фото товаров в архиве не хранятся: на сайте и в фидах такие товары не показываются.

Вернётся товар из архива — фото снова скачаются из 1С при следующей выгрузке
(GetData1C.set_catalog_data_stock: товар не в архиве, в 1С есть главное фото,
а на сайте фото нет).
"""
import shutil
from pathlib import Path

from django.conf import settings

from catalog.models import Images, Product


def _product_folder(code_1C: str) -> Path | None:
    code = (code_1C or "").strip()
    if not code or "/" in code or "\\" in code or code in (".", ".."):
        return None
    return Path(settings.MEDIA_ROOT) / "img" / code


def purge_archived_images() -> int:
    """Удаляет у товаров в архиве строки Images и папку media/img/<код 1С>.

    Возвращает число товаров, у которых что-то удалено.
    """
    purged = 0
    for code in Product.objects.filter(is_archive=True).values_list("code_1C", flat=True):
        folder = _product_folder(code)
        if folder is not None and folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
            purged += 1
    rows, _ = Images.objects.filter(product__is_archive=True).delete()
    if purged or rows:
        print(f"Фото товаров в архиве удалены: папок {purged}, записей {rows}")
    return purged
