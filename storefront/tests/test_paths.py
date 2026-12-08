from types import SimpleNamespace

from django.test import TestCase

from storefront import paths, visibility
from storefront.tests.factories import category, link, product


class PathAndVisibilityTests(TestCase):
    def test_paths_format(self):
        section = category("Фары", parent=category("Готовые лекала"))
        item = product("Плёнка", category=section)
        fitment = link(item)
        generation = fitment.generation
        model = generation.car_model

        self.assertEqual(paths.category_path(section), "/catalog/gotovye-lekala/fary/")
        self.assertEqual(paths.make_path(model.make), "/cars/aito/")
        self.assertEqual(paths.model_path(model), "/cars/aito/m5/")
        self.assertEqual(paths.generation_path(generation), "/cars/aito/m5/i/")
        self.assertEqual(paths.product_path(item), "/product/plenka/")
        self.assertEqual(paths.link_path(fitment), "/cars/aito/m5/i/plenka/")
        self.assertEqual(paths.page_path(SimpleNamespace(slug="dostavka")), "/info/dostavka/")

    def test_hidden_category_hides_subtree(self):
        root = category("Удалено(архив)", show=False)
        child = category("Фары", parent=root)
        leaf = category("Toyota", parent=child)
        hidden = product("Скрытый", category=leaf)
        visible = product("Видимый")

        self.assertEqual(visibility.hidden_category_ids(), {root.pk, child.pk, leaf.pk})
        self.assertFalse(visibility.is_visible(hidden))
        self.assertTrue(visibility.is_visible(visible))
        self.assertQuerySetEqual(visibility.visible_products(), [visible])

    def test_archive_not_visible(self):
        archived = product("Архивный", archive=True)
        self.assertFalse(visibility.is_visible(archived))
        self.assertFalse(visibility.visible_products().exists())

    def test_visible_links_follow_product_visibility(self):
        visible = link(product("Видимый"))
        link(product("Архивный", archive=True))
        hidden_category = category("Скрытая категория", show=False)
        link(product("Скрытый", category=hidden_category))

        self.assertQuerySetEqual(visibility.visible_links(), [visible])
