from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase

from catalog.models import Category, Product
from src.lekala_class.class_1C.GetData1C import GetData1C


class SiteSlugTests(TestCase):
    def create_category(self, name, parent=None):
        return Category.objects.create(uuid_1C=uuid4(), name=name, parent=parent)

    def create_product(self, name):
        return Product.objects.create(uuid_1C=uuid4(), name=name, code_1C=str(uuid4()))

    def test_category_slug_unique_among_siblings(self):
        fary = self.create_category("Фары")
        stoyki = self.create_category("Стойки")
        first = self.create_category("TOYOTA", fary)
        second = self.create_category("TOYOTA", stoyki)
        sibling = self.create_category("TOYOTA", fary)

        self.assertEqual((first.slug, first.slug_path), ("toyota", "fary/toyota"))
        self.assertEqual((second.slug, second.slug_path), ("toyota", "stoyki/toyota"))
        self.assertEqual((sibling.slug, sibling.slug_path), ("toyota-2", "fary/toyota-2"))

    def test_category_path_follows_parent_move(self):
        from catalog.site_slugs import refresh_category_paths

        root = self.create_category("Готовые лекала")
        fary = self.create_category("Фары")
        toyota = self.create_category("TOYOTA", fary)
        fary.parent = root
        fary.save(update_fields=["parent"])
        refresh_category_paths()

        toyota.refresh_from_db()
        self.assertEqual(toyota.slug, "toyota")
        self.assertEqual(toyota.slug_path, "gotovye-lekala/fary/toyota")

    def test_category_move_to_sibling_with_same_slug(self):
        fary = self.create_category("Фары")
        stoyki = self.create_category("Стойки")
        existing = self.create_category("Toyota", fary)
        moving = self.create_category("Toyota", stoyki)
        moving.parent = fary
        moving.save(update_fields=["parent"])

        existing.refresh_from_db()
        moving.refresh_from_db()
        self.assertEqual(existing.slug_path, "fary/toyota")
        self.assertEqual(moving.slug_path, "fary/toyota-2")

    def test_product_slug_from_name_truncated(self):
        name = "Плёнка для оклейки фар BMW 5-series (VII) (FL 2020-2023) " + "комплект " * 12
        first = self.create_product(name)
        second = self.create_product(name)

        self.assertTrue(first.slug.startswith("plenka-dlya-okleyki-far-bmw-5-series"))
        self.assertLessEqual(len(first.slug), 80)
        self.assertLessEqual(len(second.slug), 80)
        self.assertTrue(second.slug.endswith("-2"))

    def test_slug_kept_on_rename(self):
        category = self.create_category("Фары")
        product = self.create_product("Плёнка для фар")
        category.name = "Лекала для фар"
        category.save()
        product.name = "Лекала для фар и фонарей"
        product.save()

        category.refresh_from_db()
        product.refresh_from_db()
        self.assertEqual(category.slug, "fary")
        self.assertEqual(product.slug, "plenka-dlya-far")

    def test_import_refreshes_category_paths(self):
        old_root = self.create_category("Старый раздел")
        new_root = self.create_category("Готовые лекала")
        fary = self.create_category("Фары", old_root)
        toyota = self.create_category("Toyota", fary)
        # Потомок остаётся в базе, хотя в текущем ответе 1С его нет.
        payload = {"value": [
            {"ref_key": str(new_root.uuid_1C), "parent_key": GetData1C.ROOT_UUID_1C,
             "description": new_root.name},
            {"ref_key": str(fary.uuid_1C), "parent_key": str(new_root.uuid_1C),
             "description": fary.name},
        ]}
        with patch.object(GetData1C, "get_category", return_value=payload):
            GetData1C().set_category_catalog()

        toyota.refresh_from_db()
        self.assertEqual(toyota.slug_path, "gotovye-lekala/fary/toyota")

    def test_import_survives_stale_descendant_path(self):
        fary = self.create_category("Фары")
        archive = self.create_category("Удалено(архив)")
        toyota = self.create_category("Toyota", fary)
        camry_old = self.create_category("Camry", toyota)
        new_toyota, new_camry = uuid4(), uuid4()
        root = GetData1C.ROOT_UUID_1C
        payload = {"value": [
            {"ref_key": str(archive.uuid_1C), "parent_key": root, "description": archive.name},
            {"ref_key": str(fary.uuid_1C), "parent_key": root, "description": fary.name},
            {"ref_key": str(toyota.uuid_1C), "parent_key": str(archive.uuid_1C), "description": "Toyota"},
            {"ref_key": str(new_toyota), "parent_key": str(fary.uuid_1C), "description": "Toyota"},
            {"ref_key": str(new_camry), "parent_key": str(new_toyota), "description": "Camry"},
        ]}

        with patch.object(GetData1C, "get_category", return_value=payload):
            GetData1C().set_category_catalog()

        paths = list(Category.objects.values_list("slug_path", flat=True))
        self.assertTrue(all(paths))
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(Category.objects.get(uuid_1C=new_camry).slug_path, "fary/toyota/camry")
        camry_old.refresh_from_db()
        self.assertEqual(camry_old.slug_path, f"{archive.slug_path}/toyota/camry")

    def test_save_under_parent_without_path_preserves_root_path(self):
        from catalog.site_slugs import refresh_category_paths

        fary = self.create_category("Фары")
        parent = self.create_category("Toyota")
        Category.objects.filter(pk=parent.pk).update(slug_path=None)
        parent.refresh_from_db()

        child = self.create_category("Фары", parent)

        fary.refresh_from_db()
        self.assertEqual(fary.slug_path, "fary")
        self.assertIsNone(child.slug_path)

        refresh_category_paths()
        child.refresh_from_db()
        self.assertEqual(child.slug_path, "toyota/fary")
