import os
from datetime import datetime
from typing import Dict

from django.conf import settings

from catalog.models import (
    Category,
    NameAdditionalAttributes,
    Prices,
    Product,
    TypePrices,
    ValueAdditionalAttributes,
)
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter
from src.lekala_class.class_1C.ExChange1C import ExChange1C


class GetData1C(ExChange1C):
    def __init__(self):
        super().__init__()

    def set_name_attribute(self):
        data_name_attrib = self.get_name_additional_attributes()["value"]
        for item in data_name_attrib:
            NameAdditionalAttributes.objects.update_or_create(
                uuid_1C=item["ref_key"],
                defaults={"name_attribute": item["description"]},
            )

    ROOT_UUID_1C = "00000000-0000-0000-0000-000000000000"

    def set_category_catalog(self):
        data_category = self.get_category()["value"]
        if not data_category:
            print(
                "1С не вернула ни одной категории — дерево категорий не обновлено. "
                "Проверь доступность /categories (см. ошибку запроса выше)."
            )
            return

        by_ref = {item["ref_key"]: item for item in data_category}
        children = {}
        for item in data_category:
            parent_key = item["parent_key"]
            if parent_key != self.ROOT_UUID_1C and parent_key not in by_ref:
                print(
                    f"Категория {item['description']} ({item['ref_key']}) ссылается на "
                    f"отсутствующего родителя {parent_key} — поднята в корень"
                )
                parent_key = self.ROOT_UUID_1C
            children.setdefault(parent_key, []).append(item)

        # Обход в ширину от корня: родитель всегда сохранён раньше потомка,
        # поэтому глубина дерева ничем не ограничена (MPTT тоже требует
        # такого порядка вставки).
        queue = [(item, None) for item in children.get(self.ROOT_UUID_1C, [])]
        processed = 0
        while queue:
            item, parent = queue.pop(0)
            category, _ = Category.objects.update_or_create(
                uuid_1C=item["ref_key"],
                defaults={"name": item["description"], "parent": parent},
            )
            processed += 1
            for child in children.get(item["ref_key"], []):
                queue.append((child, category))

        if processed != len(data_category):
            print(
                f"Из 1С получено категорий: {len(data_category)}, сохранено: {processed}. "
                "Недостающие недостижимы от корня (циклическая ссылка parent_key)."
            )
        else:
            print(f"Категории обновлены: {processed}")

    def set_type_price(self):
        suffix_type_price = {
            "Закупочная": "cost_price",
            "Оптовая": "wholesale_price",
            "Опт2": "wholesale_price_2",
            "Опт3": "wholesale_price_3",
            "Розничная": "retail_price",
        }
        data_type_price = self.get_type_price()["value"]
        for item in data_type_price:
            TypePrices.objects.update_or_create(
                uuid_1C=item["ref_key"],
                defaults={
                    "type_price": item["description"],
                    "suffix": suffix_type_price[item["description"]],
                },
            )

    def save_image_errors_to_excel(self, data_list, file_path="ошибки_изображений.xlsx"):
        if os.path.exists(file_path):
            wb = load_workbook(file_path)
            ws = wb.active
        else:
            wb = Workbook()
            ws = wb.active
            ws.title = "Ошибки загрузки"
            headers = ["Наименование товара", "Артикул в 1С"]
            ws.append(headers)

        for row in data_list:
            ws.append(row[:2])

        for col in ws.iter_cols(min_row=1, max_row=ws.max_row, max_col=2):
            max_length = 0
            column_letter = get_column_letter(col[0].column)
            for cell in col:
                if cell.value:
                    max_length = max(max_length, len(str(cell.value)))
            ws.column_dimensions[column_letter].width = max_length + 2

        wb.save(file_path)

    def get_quantity_in_order(self) -> Dict[str, int]:
        quantities: Dict[str, int] = {}
        try:
            orders = self.get_orders_in_shipping().get("value", [])
        except Exception as exc:
            print(f"Ошибка при получении резервов: {exc}")
            return quantities

        for order in orders:
            for item in order.get("items", []):
                try:
                    product_key = str(item["nomenclature_key"])
                    quantity = int(item["quantity"])
                except (KeyError, ValueError, TypeError) as exc:
                    print(f"Ошибка количества в резерве: {exc}")
                    continue
                quantities[product_key] = quantities.get(product_key, 0) + quantity

        return quantities

    @staticmethod
    def _zero_stock_category_ids():
        """Категории, товарам которых остаток ставится 0 независимо от 1С.

        Корни берутся из settings.ZERO_STOCK_CATEGORY_UUIDS, ноль получает
        всё их поддерево. Ноль дальше штатно уходит на маркетплейсы.
        """
        uuids = getattr(settings, "ZERO_STOCK_CATEGORY_UUIDS", None) or []
        ids = set()
        for root in Category.objects.filter(uuid_1C__in=uuids):
            ids.update(
                root.get_descendants(include_self=True).values_list("id", flat=True)
            )
        return ids

    def set_catalog_data_stock(self, data_catalog, async_images=False):
        type_prices = TypePrices.objects.all()
        zero_stock_category_ids = self._zero_stock_category_ids()

        for item in data_catalog:
            try:
                stock = max(int(item.get("in_stock") or 0), 0)
                product_before = Product.objects.filter(uuid_1C=item["ref_key"]).first()
                should_refresh_details = (
                    product_before is None
                    or product_before.data_version != item.get("data_version")
                )

                defaults = {
                    "article_1C": item["article"].strip(),
                    "code_1C": item["code"],
                    "data_version": item.get("data_version") or "",
                    "name": item["description"].strip(),
                    "description": item["description_text"],
                    "stock": stock,
                    "main_img_uuid": item.get("picture_file_key") or None,
                }

                # Основной источник метки «архив»: 1С отдаёт помеченные на
                # удаление товары вместе с живыми, с deletion_mark: true.
                # Второй источник — archive_missing_products по составу
                # выгрузки: он ловит товары, которые из /products пропали
                # совсем (перенесены в 1С в «Удалено(архив)»).
                deletion_mark = item.get("deletion_mark")
                if deletion_mark is not None:
                    defaults["is_archive"] = bool(deletion_mark)
                    if deletion_mark:
                        defaults["stock"] = 0

                # Категории может не быть в дереве сайта: в 1С её перенесли в
                # «Удалено(архив)», и /categories её больше не отдаёт. Тогда
                # обновляем товару всё остальное, а категорию оставляем прежней.
                category = Category.objects.filter(uuid_1C=item["parent_key"]).first()
                if category is not None:
                    defaults["category"] = category
                elif product_before is None:
                    print(
                        f"Пропущен новый товар {item['description'].strip()} "
                        f"({item['article'].strip()}): категория {item['parent_key']} "
                        f"отсутствует в дереве сайта"
                    )
                    continue
                else:
                    print(
                        f"Товар {item['description'].strip()} ({item['article'].strip()}): "
                        f"категория {item['parent_key']} не найдена (архив в 1С) — "
                        f"оставлена прежняя «{product_before.category}»"
                    )

                effective_category_id = (
                    category.id if category is not None else product_before.category_id
                )
                if effective_category_id in zero_stock_category_ids:
                    defaults["stock"] = 0

                product, created = Product.objects.update_or_create(
                    uuid_1C=item["ref_key"],
                    defaults=defaults,
                )

                price_by_type = {
                    str(price["price_type_key"]): price.get("price", 0)
                    for price in item.get("prices", [])
                }
                price_dict = {
                    type_price.suffix: price_by_type.get(str(type_price.uuid_1C), 0)
                    for type_price in type_prices
                }
                Prices.objects.update_or_create(product=product, defaults=price_dict)

                if should_refresh_details:
                    print(
                        f"Создана/обновлена номенклатура "
                        f"{product.name} {product.article_1C}"
                    )
                    if created:
                        os.makedirs("logs", exist_ok=True)
                        with open("logs/new_item.log", "a", encoding="utf-8") as log_file:
                            log_file.write(
                                f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\t"
                                f"{product.name}\t{product.article_1C}\t{product.code_1C}\n"
                            )

                    for attribute in item.get("additional_attributes", []):
                        ValueAdditionalAttributes.objects.update_or_create(
                            product=product,
                            attribute_name=NameAdditionalAttributes.objects.get(
                                uuid_1C=attribute["property_key"]
                            ),
                            defaults={"value_attribute": attribute["value"]},
                        )

                    if async_images:
                        from catalog.tasks import update_product_images

                        update_product_images.delay(str(product.uuid_1C))
                    else:
                        self.get_img(product.uuid_1C)
            except Exception as exc:
                print(f"Пропущен товар {item.get('ref_key')}: {exc}")
                continue
