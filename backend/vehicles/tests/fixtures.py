"""Данные из примера ТЗ 1С, раздел 8.5 (AITO M5 / M7) и ручная марка LADA."""
import uuid

from catalog.models import Category, Product

M5_LINK = "11111111-0000-0000-0000-000000000001"
M7_LINK = "11111111-0000-0000-0000-000000000002"
M5_GEN = "22222222-0000-0000-0000-000000000001"
M7_GEN = "22222222-0000-0000-0000-000000000002"
LADA_LINK = "11111111-0000-0000-0000-000000000003"
LADA_GEN = "22222222-0000-0000-0000-000000000003"

TEMPLATE = "Бронеплёнка для оклейки фар {make} {model} ({generation}) ({years})"


def m5_entry(**overrides):
    entry = {
        "id": M5_LINK, "generation_id": M5_GEN,
        "avito_make_id": "17351846", "avito_model_id": "17351851", "avito_generation_id": "22527119",
        "make": "AITO", "model": "M5", "generation": "I рестайлинг",
        "year_from": 2024, "year_to": 2026, "in_production": True, "years": "2024-",
        "site_name": "Бронеплёнка для оклейки фар AITO M5 (I рестайлинг) (2024-)",
        "has_images": True,
        "images": [
            {"id": "33333333-0000-0000-0000-00000000000a", "is_main": True, "order": 1, "version": "a1"},
            {"id": "33333333-0000-0000-0000-00000000000b", "is_main": False, "order": 2, "version": "b1"},
        ],
        "generation_images": [
            {"id": "44444444-0000-0000-0000-000000000001", "is_main": True, "order": 1, "version": "g1"},
        ],
    }
    entry.update(overrides)
    return entry


def m7_entry(**overrides):
    entry = {
        "id": M7_LINK, "generation_id": M7_GEN,
        "avito_make_id": "17351846", "avito_model_id": "17496050", "avito_generation_id": "22692664",
        "make": "AITO", "model": "M7", "generation": "I рестайлинг",
        "year_from": 2023, "year_to": 2026, "in_production": True, "years": "2023-",
        "site_name": "Бронеплёнка для оклейки фар AITO M7 (I рестайлинг) (2023-)",
        "has_images": False, "images": [], "generation_images": [],
    }
    entry.update(overrides)
    return entry


def lada_entry(make="LADA", **overrides):
    entry = {
        "id": LADA_LINK, "generation_id": LADA_GEN,
        "avito_make_id": None, "avito_model_id": None, "avito_generation_id": None,
        "make": make, "model": "XRAY", "generation": "I",
        "year_from": 2015, "year_to": 2022, "in_production": False, "years": "2015-2022",
        "site_name": f"Бронеплёнка для оклейки фар {make} XRAY (I) (2015-2022)",
        "has_images": False, "images": [], "generation_images": [],
    }
    entry.update(overrides)
    return entry


def make_product(code="AIM5", template=TEMPLATE, category=None):
    category = category or Category.objects.create(uuid_1C=uuid.uuid4(), name="Лекала для фар")
    return Product.objects.create(
        uuid_1C=uuid.uuid4(), article_1C=code, code_1C=code, data_version="1",
        name="Бронеплёнка фары AITO M5 / M7 комплект", description="", category=category,
        site_name_template=template,
    )
