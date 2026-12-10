from django.test import TestCase
from rest_framework.test import APIClient

from storefront.og_image import og_image_url
from storefront.tests.factories import MediaMixin, category, image_file, link, product


class CarTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.api = APIClient()

    def test_makes_with_counts(self):
        film = product("Плёнка для фар")
        aito = link(film).generation.car_model.make
        link(film, model="M7")
        link(product("Плёнка для стоек"))
        link(product("Архивная плёнка", archive=True))
        link(product("Плёнка для Geely"), make="Geely")
        link(product("Плёнка для неизвестной марки"), make="Unknown")
        lada = link(product("Плёнка для LADA"), make="LADA", model="Vesta").generation.car_model.make
        lada.sort_order = 1
        lada.save(update_fields=["sort_order"])
        aito.logo.save("aito.png", image_file("aito.png"))

        response = self.api.get("/api/v1/cars/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [
            {"name": "LADA", "slug": "lada", "path": "/cars/lada/", "logo": None, "count": 1, "aliases": ["лада"]},
            {
                "name": "AITO", "slug": "aito", "path": "/cars/aito/", "logo": "/media/vehicles/makes/aito.png",
                "count": 3, "aliases": ["айто"],
            },
            {"name": "Geely", "slug": "geely", "path": "/cars/geely/", "logo": None, "count": 1, "aliases": ["джили"]},
            {"name": "Unknown", "slug": "unknown", "path": "/cars/unknown/", "logo": None, "count": 1, "aliases": []},
        ])

    def test_make_with_only_hidden_products_absent(self):
        link(product("Видимая плёнка"))
        link(product("Архивная плёнка", archive=True), make="BMW")
        hidden = category("Удалено(архив)", show=False)
        child = category("Фары", parent=hidden)
        hidden_product = product("Плёнка в скрытой категории", category=child)
        link(hidden_product, make="Toyota")
        link(hidden_product, model="M7")
        link(hidden_product, generation="II", year_from=2025)

        response = self.api.get("/api/v1/cars/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([make["slug"] for make in response.json()], ["aito"])
        self.assertEqual(response.json()[0]["count"], 1)
        self.assertEqual([model["name"] for model in self.api.get("/api/v1/cars/aito/").json()["models"]], ["M5"])
        self.assertEqual(
            [gen["title"] for gen in self.api.get("/api/v1/cars/aito/m5/").json()["generations"]], ["I 2023-"],
        )
        for path in ("bmw/", "toyota/", "aito/m7/", "aito/m5/ii/"):
            with self.subTest(path=path):
                self.assertEqual(self.api.get(f"/api/v1/cars/{path}").status_code, 404)

    def test_models_and_generations_order_and_images(self):
        link(product("Плёнка для M7"), model="M7")
        middle = link(product("Плёнка для поколения II"), generation="II", year_from=2024, generation_images=2)
        first_photo, main_photo = middle.generation.images.all()
        first_photo.is_main = False
        first_photo.save(update_fields=["is_main"])
        main_photo.is_main = True
        main_photo.save(update_fields=["is_main"])
        older = link(product("Плёнка для поколения I"), generation_images=1)
        older_photo = older.generation.images.get()
        older_photo.is_main = False
        older_photo.save(update_fields=["is_main"])
        link(product("Плёнка для поколения III"), generation="III", year_from=2025)
        link(product("Другая плёнка для поколения II"), generation="II", year_from=2024)
        link(product("Архивная плёнка", archive=True), generation="IV", year_from=2026, generation_images=1)

        response = self.api.get("/api/v1/cars/aito/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "name": "AITO",
            "path": "/cars/aito/",
            "logo": None,
            "breadcrumbs": [{"name": "AITO", "path": "/cars/aito/"}],
            "models": [
                {"name": "M5", "path": "/cars/aito/m5/", "image": main_photo.image.url, "count": 4},
                {"name": "M7", "path": "/cars/aito/m7/", "image": None, "count": 1},
            ],
            "seo": {
                "title": "Лекала PPF для AITO",
                "description": "Готовые лекала для оклейки AITO полиуретановой плёнкой: 2 модели, 5 позиций. В наличии, доставка по России.",
                "canonical": "/cars/aito/", "noindex": False, "image": None,
            },
        })

        response = self.api.get("/api/v1/cars/aito/m5/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "name": "M5",
            "path": "/cars/aito/m5/",
            "breadcrumbs": [
                {"name": "AITO", "path": "/cars/aito/"},
                {"name": "M5", "path": "/cars/aito/m5/"},
            ],
            "generations": [
                {"title": "III 2025-", "years": "2025-", "path": "/cars/aito/m5/iii/", "image": None, "count": 1},
                {"title": "II 2024-", "years": "2024-", "path": "/cars/aito/m5/ii/", "image": main_photo.image.url, "count": 2},
                {"title": "I 2023-", "years": "2023-", "path": "/cars/aito/m5/i/", "image": older_photo.image.url, "count": 1},
            ],
            "seo": {
                "title": "Лекала PPF для AITO M5",
                "description": "Готовые лекала для оклейки AITO M5 полиуретановой плёнкой: все поколения, 4 позиции. В наличии, доставка по России.",
                "canonical": "/cars/aito/m5/", "noindex": False,
                "image": og_image_url(main_photo.image),
            },
        })

    def test_generation_detail_titles(self):
        fitment = link(product("Плёнка для фар"), images=1, generation_images=2)
        first, second = fitment.generation.images.all()
        first.order = 3
        first.save(update_fields=["order"])

        response = self.api.get("/api/v1/cars/aito/m5/i/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "title": "I 2023-",
            "years": "2023-",
            "path": "/cars/aito/m5/i/",
            "images": [second.image.url, first.image.url],
            "breadcrumbs": [
                {"name": "AITO", "path": "/cars/aito/"},
                {"name": "M5", "path": "/cars/aito/m5/"},
                {"name": "I 2023-", "path": "/cars/aito/m5/i/"},
            ],
            "seo": {
                "title": "Лекала PPF для AITO M5 I 2023-",
                "description": "Готовые лекала для оклейки AITO M5 I 2023- полиуретановой плёнкой: 1 позиция. В наличии, доставка по России.",
                "canonical": "/cars/aito/m5/i/", "noindex": False, "image": og_image_url(first.image),
            },
        })
        from storefront.serializers import vehicle_title

        self.assertEqual(vehicle_title(fitment.generation), "AITO M5 I 2023-")

    def test_unknown_slug_404(self):
        link(product("Плёнка для AITO"))
        link(product("Плёнка для Geely"), make="Geely", model="Monjaro", generation="II")

        for path in ("unknown/", "aito/unknown/", "aito/m5/unknown/", "aito/monjaro/", "aito/m5/ii/"):
            with self.subTest(path=path):
                response = self.api.get(f"/api/v1/cars/{path}")

                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.headers["Content-Type"], "application/json")
                self.assertIn("detail", response.json())
