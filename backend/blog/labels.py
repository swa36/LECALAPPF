"""Подписи привязок и товаров для редактора, ленты и меток статьи."""

from storefront.paths import product_path
from storefront.serializers import vehicle_title

# Короткие названия видов лекал для меток и фильтров. Незнакомый раздел показываем полным именем.
KIND_NAMES = {
    "antigraviynye-zashchitnye-plenki": "Антигравийная плёнка",
    "lekala-vnutrennikh-porogov-avtomobilya": "Пороги",
    "lekala-dlya-datchikov-parkovki": "Датчики парковки",
    "lekala-dlya-zerkal-zadnego-vida": "Зеркала",
    "lekala-dlya-kamer-krugovogo-obzora": "Камеры",
    "lekala-dlya-kromki-dverey": "Кромка дверей",
    "lekala-dlya-salona-avtomobilya": "Салон",
    "lekala-dlya-stoek-dverey-avtomobilya": "Стойки дверей",
    "lekala-dlya-stoek-lobovogo-stekla": "Стойки лобового стекла",
    "lekala-dlya-farfonarey-avtomobilya": "Фары и фонари",
    "lekala-dlya-ekranov-multimedia-pribornykh-paneley-klimat-kontrolya": "Экраны",
    "lekala-zony-pogruzki-zadnego-bampera": "Зона погрузки",
    "lekala-lyuchka-benzobaka-i-zaryadki": "Лючок бензобака",
    "lekala-pod-ruchkamiruchek-avtomobilya": "Ручки дверей",
    "lekala-polosy-nad-lobovym-steklom": "Полоса над лобовым стеклом",
    "lekala-ugolki-na-perednie-krylya": "Уголки крыльев",
    "zashchitnoe-steklo-ekranov-multimedia-pribornykh-paneley-klimat-kontrolya": "Стекло на экраны",
}


def kind_name(slug, name):
    return KIND_NAMES.get(slug) or name.strip()


def car_name(kind, obj):
    if kind == "makes":
        return obj.name
    if kind == "car_models":
        return f"{obj.make.name} {obj.name}"
    return vehicle_title(obj)


def option(kind, obj):
    """Вариант привязки в редакторе. kind — имя поля статьи."""
    if kind == "categories":
        label = obj.name.strip()
    else:
        label = car_name(kind, obj) + {"makes": ", все модели", "car_models": ", все поколения"}.get(kind, "")
    return {"kind": kind, "id": obj.pk, "label": label}


def item(product):
    """Товар в редакторе; нужны site_images из card_queryset_products."""
    image = next(iter(product.site_images), None)
    return {
        "id": product.pk,
        "name": product.name,
        "article": product.article_1C,
        "path": product_path(product),
        "image": image.image.url if image else None,
    }
