from datetime import UTC, datetime

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from reviews.models import Review, ReviewPhoto
from storefront.tests.factories import link, product

LONG = "Плёнка легла ровно, все вырезы совпали, клеил сам первый раз"


class ReviewApiTests(TestCase):
    number = 0

    def review(self, item, **fields):
        self.number += 1
        return Review.objects.create(**{
            "source": "wb", "external_id": str(self.number), "product": item, "rating": 5, "text": LONG,
            "posted_at": datetime(2026, 12, 1, 22, 30, tzinfo=UTC), **fields,
        })

    def best(self):
        response = APIClient().get("/api/v1/reviews/best/")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_best_shows_only_suitable_reviews(self):
        item = product("Плёнка")
        good = self.review(item)
        for fields in (
            {"rating": 4}, {"text": "Супер"}, {"cons": "Долго везли"}, {"status": Review.HIDDEN},
            {"text": "Валяется в подлокотнике месяц. Руки не доходят приклеить"},
            {"text": "Ещё не клеил, но выглядит качественно, упаковано хорошо"},
            {"status": Review.CHECK}, {"product": None}, {"product": product("Архив", archive=True)},
        ):
            self.review(**{"item": item, **fields} if "product" not in fields else {"item": None, **fields})
        self.assertEqual(self.best(), [{
            "id": good.pk, "source_name": "Wildberries", "rating": 5, "date": "02.12.2026", "text": LONG,
            "pros": "", "cons": "", "photos": [], "product": {"name": "Плёнка", "path": f"/product/{item.slug}/"},
        }])

    def test_best_gives_nine_reviews_of_different_products(self):
        for index in range(11):
            item = product(f"Плёнка {index}")
            self.review(item)
            self.review(item)
        names = [review["product"]["name"] for review in self.best()]
        self.assertEqual((len(names), len(set(names))), (9, 9))

    def test_best_links_to_canonical_car_page(self):
        item = product("Плёнка")
        link(item, generation="II", year_from=2024)
        first = link(item, generation="I", year_from=2020)
        self.review(item)
        self.assertEqual(self.best()[0]["product"]["path"], f"/cars/aito/m5/{first.generation.slug}/{item.slug}/")
        link(item, make="BMW", model="X5")
        self.assertEqual(self.best()[0]["product"]["path"], f"/product/{item.slug}/")

    def test_card_shows_ratings_four_and_five_newest_first(self):
        item = product("Плёнка")
        fitment = link(item)
        old = self.review(item, rating=4, source="avito", text="Норм", posted_at=datetime(2025, 1, 5, tzinfo=UTC))
        new = self.review(item)
        self.review(item, rating=3)
        self.review(item, status=Review.HIDDEN)
        self.review(product("Другая"))
        car = f"/api/v1/cars/aito/m5/{fitment.generation.slug}/{item.slug}/"
        for path in (f"/api/v1/products/{item.slug}/", car):
            reviews = APIClient().get(path).json()["reviews"]
            self.assertEqual([(r["id"], r["source_name"]) for r in reviews], [(new.pk, "Wildberries"), (old.pk, "Авито")])

    def test_hidden_photo_is_not_shown(self):
        item = product("Плёнка")
        review = self.review(item)
        ReviewPhoto.objects.create(review=review, source_key="a", image="reviews/a.jpg", order=1)
        ReviewPhoto.objects.create(review=review, source_key="b", image="reviews/b.jpg", order=0)
        ReviewPhoto.objects.create(review=review, source_key="c", image="reviews/c.jpg", is_hidden=True)
        expected = [{"url": "/media/reviews/b.jpg"}, {"url": "/media/reviews/a.jpg"}]
        self.assertEqual(self.best()[0]["photos"], expected)
        card = APIClient().get(f"/api/v1/products/{item.slug}/").json()
        self.assertEqual(card["reviews"][0]["photos"], expected)

    def test_best_prefers_reviews_with_photos(self):
        def add(name, hidden=False):
            item = product(name)
            self.review(item)
            ReviewPhoto.objects.create(
                review=self.review(item), source_key="a", image="reviews/a.jpg", is_hidden=hidden,
            )

        def counts():
            reviews = self.best()
            return len(reviews), sum(bool(review["photos"]) for review in reviews)

        for index in range(10):
            add(f"Без фото {index}", hidden=True)
        for index in range(7):
            add(f"С фото {index}")
        self.assertEqual(counts(), (9, 7))
        for index in range(7, 12):
            add(f"С фото {index}")
        self.assertEqual(counts(), (9, 9))

    def test_only_superuser_is_sent_to_admin(self):
        review = self.review(product("Плёнка"))
        urls = {
            "/api/v1/reviews/admin/": reverse("admin:reviews_review_changelist"),
            f"/api/v1/reviews/{review.pk}/admin/": reverse("admin:reviews_review_change", args=[review.pk]),
        }
        create = get_user_model().objects.create_user
        client = APIClient()
        for user in (None, create("buyer"), create("staff", is_staff=True), create("boss", is_staff=True, is_superuser=True)):
            if user:
                client.force_login(user)
                self.assertEqual(client.get("/api/v1/account/me/").json()["can_open_reviews_admin"], user.is_superuser)
            for url, target in urls.items():
                with self.subTest(user=user, url=url):
                    response = client.get(url)
                    if user and user.is_superuser:
                        self.assertRedirects(response, target)
                        self.assertIn("no-store", response["Cache-Control"])
                    else:
                        self.assertEqual(response.status_code, 404)
