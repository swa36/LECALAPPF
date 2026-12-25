from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from blog import labels, publishing
from catalog.models import Category, Prices, Product
from shop.models import Customer
from storefront.paths import category_path
from storefront.tests import factories

from .base import TEXT, CatalogCase, product_block

ROOT = "/api/v1/blog/"


class PublicTests(CatalogCase):
    def get(self, path, status=200, **params):
        response = self.client.get(ROOT + path, params)
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def test_nothing_unpublished_is_visible(self):
        draft = self.make_article(title="Черновик", for_all=True)
        live = self.publish(title="Была", for_all=True)
        publishing.unpublish(live.pk, live.revision, self.editor)
        self.assertEqual(self.get("state/"), {"has_articles": False, "latest": None})
        self.assertEqual(self.get("articles/")["results"], [])
        self.assertEqual(self.get(f"for-product/{self.linked.slug}/"), [])
        self.get(f"articles/{live.slug}/", status=404)
        self.assertEqual(self.client.get("/api/v1/sitemap/").json()["articles"], [])
        self.assertIsNone(draft.slug)

    def test_unfinished_edits_are_not_visible(self):
        live = self.publish(for_all=True)
        publishing.save_draft(live.pk, {"title": "Секрет"}, live.revision, self.editor)
        for path in ("state/", "articles/", f"articles/{live.slug}/", f"for-product/{self.linked.slug}/"):
            self.assertNotIn("Секрет", str(self.get(path)))

    def test_article_page(self):
        Prices.objects.filter(product=self.brand_edge).update(wholesale_price=300)
        live = self.publish(
            title="Салон BMW", description="О салоне", makes=[self.bmw.pk], categories=[self.salon.pk],
            products=[self.any_edge.pk],
            blocks=[
                TEXT, product_block(self.brand_edge), product_block(self.archived),
                {"id": "v", "type": "video", "data": {"url": "https://youtu.be/G8xaI99OW4Y"}},
                {"id": "w", "type": "warning", "data": {"text": "Осторожно"}},
            ],
        )
        path = f"articles/{live.slug}/"
        data = self.get(path)
        self.assertEqual([block["type"] for block in data["blocks"]], ["paragraph", "product", "video", "warning"])
        self.assertEqual(data["blocks"][2]["video"]["provider"], "YouTube")
        self.assertEqual([product["id"] for product in data["products"]], [self.brand_edge.pk, self.any_edge.pk])
        self.assertEqual(data["products"][0]["card"]["price"], 500)
        self.assertEqual(data["links"], [
            {"name": "BMW", "path": "/cars/bmw/"},
            {"name": "Салон", "path": category_path(self.salon)},
        ])
        self.assertEqual(data["seo"]["canonical"], f"/blog/{live.slug}/")
        self.assertFalse(data["seo"]["noindex"])
        self.assertTrue(data["seo"]["image"])

        dealer = User.objects.create_user("dealer@example.ru", password="x")
        Customer.objects.update_or_create(user=dealer, defaults={"type_price": "wholesale_price"})
        self.client.force_login(dealer)
        self.assertEqual(self.get(path)["products"][0]["card"]["price"], 300)
        self.assertIn("Cookie", self.client.get(ROOT + path)["Vary"])

    def test_kind_without_products_has_no_link(self):
        # Страница такого раздела отвечает 404.
        live = self.publish(categories=[self.salon.pk, self.edge.pk, self.glass.pk])
        Category.objects.filter(pk=self.salon.pk).update(show_on_site=False)
        Product.objects.filter(pk=self.screen.pk).update(is_archive=True)
        links = {link["name"]: link["path"] for link in self.get(f"articles/{live.slug}/")["links"]}
        self.assertEqual(
            [links[labels.kind_name(kind.slug, kind.name)] for kind in (self.salon, self.edge, self.glass)],
            [None, category_path(self.edge), None],
        )

    def test_product_block(self):
        article = self.publish(makes=[self.bmw.pk])
        for product in (self.linked, self.brand_edge, self.screen):
            self.assertEqual(self.get(f"for-product/{product.slug}/")[0]["slug"], article.slug)
        self.assertEqual(self.get(f"for-product/{self.lada.slug}/"), [])
        self.assertEqual(self.get("for-product/absent/"), [])
        self.assertEqual(self.get(f"for-product/{self.archived.slug}/"), [])

    def test_product_block_on_a_car_page(self):
        other = self.publish(generations=[self.other_generation.pk])
        current = self.publish(car_models=[self.x5.pk])
        car = f"bmw/x5/{self.generation.slug}"
        path = f"for-product/{self.linked.slug}/"
        self.assertEqual([row["id"] for row in self.get(path)], [other.pk, current.pk])
        self.assertEqual([row["id"] for row in self.get(path, car=car)], [current.pk, other.pk])
        self.assertEqual(len(self.get(path, car="\0/x/y")), 2)

    def test_feed_filters(self):
        both = self.publish(generations=[self.generation.pk, self.other_generation.pk], categories=[self.salon.pk])
        lada = self.publish(makes=[self.vaz.pk], categories=[self.edge.pk])
        data = self.get("articles/")
        self.assertEqual([row["id"] for row in data["results"]], [lada.pk, both.pk])
        self.assertEqual(
            [(facet["slug"], facet["count"]) for facet in data["makes"]], [("bmw", 1), (self.vaz.slug, 1)],
        )
        self.assertFalse(data["seo"]["noindex"])
        data = self.get("articles/", make="bmw")
        self.assertEqual([row["id"] for row in data["results"]], [both.pk])
        self.assertEqual([facet["name"] for facet in data["categories"]], ["Салон"])
        self.assertTrue(data["seo"]["noindex"])
        self.assertEqual(data["seo"]["canonical"], "/blog/")
        self.assertEqual(self.get("articles/", make="bmw", category=self.edge.slug)["count"], 0)
        self.get("articles/", status=404, page=2)
        self.get("articles/", status=404, page="x")

    def test_feed_queries_do_not_grow(self):
        def queries():
            with CaptureQueriesContext(connection) as context:
                self.get("articles/", make="bmw")
            return len(context)

        self.publish(generations=[self.generation.pk], categories=[self.salon.pk])
        self.get("articles/")
        count = queries()
        for _ in range(3):
            self.publish(generations=[self.generation.pk], categories=[self.salon.pk])
        self.assertEqual(queries(), count)

    def test_feed_does_not_read_article_text(self):
        self.publish()
        with CaptureQueriesContext(connection) as context:
            self.get("articles/")
        sql = " ".join(query["sql"] for query in context)
        for column in ("blocks", "draft"):
            self.assertNotIn(f'"blog_article"."{column}"', sql)

    def test_article_queries_do_not_grow(self):
        def queries(products):
            live = self.publish(products=[product.pk for product in products])
            path = f"articles/{live.slug}/"
            self.get(path)
            with CaptureQueriesContext(connection) as context:
                self.get(path)
            return len(context)

        items = [factories.product(f"Т{index}", self.salon, images=1) for index in range(5)]
        self.assertEqual(queries(items[:1]), queries(items))

    def test_state(self):
        self.publish(title="Первая")
        latest = self.publish(title="Вторая")
        self.assertEqual(self.get("state/")["latest"]["slug"], latest.slug)

    def test_sitemap(self):
        live = self.publish()
        rows = self.client.get("/api/v1/sitemap/").json()["articles"]
        self.assertEqual([row["path"] for row in rows], ["/blog/", f"/blog/{live.slug}/"])
