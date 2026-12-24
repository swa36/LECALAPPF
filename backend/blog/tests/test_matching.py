from blog.brands import category_makes, pattern_kinds, product_make_id
from blog.matching import articles_for_product, coverage, related_articles
from catalog.models import Product
from storefront.tests import factories
from storefront.visibility import visible_products
from vehicles.models import Make

from .base import TEXT, CatalogCase, product_block


class MatchingTests(CatalogCase):
    def shown(self, article):
        products = {name: getattr(self, name) for name in (
            "linked", "brand_edge", "any_edge", "lada", "screen", "archived",
        )}
        return {name for name, product in products.items() if article in articles_for_product(product, limit=100)}

    def assertShown(self, expected, **links):
        article = self.publish(**links)
        self.assertEqual(self.shown(article), set(expected))
        # Счётчик редактора и карточки обязаны считать одинаково.
        total = sum(article in articles_for_product(product, limit=100) for product in Product.objects.all())
        self.assertEqual(coverage(links)["count"], total)

    def test_make_covers_products_known_only_by_section(self):
        self.assertShown({"linked", "brand_edge", "screen"}, makes=[self.bmw.pk])
        self.assertShown({"lada"}, makes=[self.vaz.pk])

    def test_model_and_generation_need_a_link(self):
        self.assertShown({"linked"}, car_models=[self.x5.pk])
        self.assertShown({"linked"}, generations=[self.generation.pk])

    def test_category_covers_everything_inside(self):
        self.assertShown({"linked", "lada"}, categories=[self.salon.pk])
        self.assertShown({"screen"}, categories=[self.glass.pk])

    def test_car_and_category_intersect(self):
        self.assertShown({"brand_edge"}, makes=[self.bmw.pk], categories=[self.edge.pk])
        self.assertShown({"linked"}, makes=[self.bmw.pk], categories=[self.salon.pk])
        self.assertShown(set(), car_models=[self.x5.pk], categories=[self.edge.pk])

    def test_direct_products_and_all(self):
        self.assertShown({"any_edge"}, products=[self.any_edge.pk])
        self.assertShown({"brand_edge", "any_edge"}, products=[self.any_edge.pk], makes=[self.bmw.pk],
                         categories=[self.edge.pk])
        self.assertShown({"linked", "brand_edge", "any_edge", "lada", "screen"}, for_all=True)
        self.assertShown(set())

    def test_product_in_text_is_shown_too(self):
        self.assertEqual(self.shown(self.publish(blocks=[TEXT, product_block(self.lada)])), {"lada"})

    def test_drafts_are_not_shown(self):
        self.make_article(for_all=True)
        self.assertFalse(articles_for_product(self.linked))

    def test_order(self):
        links = [
            {"for_all": True},
            {"categories": [self.salon.pk]},
            {"makes": [self.bmw.pk]},
            {"car_models": [self.x5.pk]},
            {"generations": [self.generation.pk]},
            {"products": [self.linked.pk]},
        ]
        articles = [self.publish(**link) for link in links][::-1]
        self.assertEqual(list(articles_for_product(self.linked)), articles[:3])
        self.assertEqual(list(articles_for_product(self.linked, limit=10)), articles)

    def test_current_car_goes_first(self):
        about_x6 = self.publish(generations=[self.other_generation.pk])
        about_x5_model = self.publish(car_models=[self.x5.pk])
        self.assertEqual(list(articles_for_product(self.linked)), [about_x6, about_x5_model])
        self.assertEqual(
            list(articles_for_product(self.linked, self.generation.pk)), [about_x5_model, about_x6],
        )

    def test_coverage_warns_about_products_without_a_car(self):
        counts = coverage({"car_models": [self.x5.pk]})
        self.assertEqual(counts, {"count": 1, "direct": 0, "by_match": 1, "brand_only": 2})
        counts = coverage({"car_models": [self.x5.pk], "categories": [self.edge.pk]})
        self.assertEqual((counts["count"], counts["brand_only"]), (0, 1))
        self.assertEqual(coverage({"makes": [self.bmw.pk]})["brand_only"], 0)

    def test_related(self):
        article = self.publish(makes=[self.bmw.pk])
        same_make = self.publish(generations=[self.generation.pk, self.other_generation.pk])
        self.publish(makes=[self.vaz.pk])
        self.assertEqual(list(related_articles(article)), [same_make])


class BrandTests(CatalogCase):
    def test_make_by_section(self):
        self.assertEqual(product_make_id(self.linked), self.bmw.pk)
        self.assertEqual(product_make_id(self.lada), self.vaz.pk)
        self.assertIsNone(product_make_id(self.any_edge))
        makes = category_makes()
        self.assertEqual(makes[self.salon_x5.pk], self.bmw.pk)
        self.assertNotIn(self.salon.pk, makes)

    def test_names_that_differ_from_1c(self):
        for section, make in (
            ("LIXIANG", "Li Auto"), ("LYNK AND CO", "Lynk & Co"), ("GREAT WAII", "Great Wall"),
            ("MOSKVICH", "Москвич"), ("UAZ", "УАЗ"), ("MERCEDES-BENZ", "Mercedes-Benz"), ("CHERY ", "Chery"),
        ):
            with self.subTest(section=section):
                item = factories.product(section, factories.category(section, self.salon))
                factories.link(factories.product(make), make, "Модель", "I")
                self.assertEqual(product_make_id(item), Make.objects.get(name=make).pk)

    def test_kinds(self):
        factories.category("Пустой вид", self.root)
        self.assertEqual(pattern_kinds(), [self.edge, self.salon, self.glass])
        self.assertTrue(visible_products().filter(pk=self.screen.pk).exists())
