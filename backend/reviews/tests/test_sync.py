from datetime import UTC, datetime
from unittest.mock import patch

from django.test import TestCase

from reviews.models import Review
from reviews.sources import SourceReview, avito_reviews, wildberries_reviews
from reviews.sync import save_reviews
from reviews.tasks import sync_reviews
from storefront.tests.factories import product
from wildberries.models import WBData

DAY = datetime(2026, 12, 1, 22, 30, tzinfo=UTC)


def incoming(external_id="1", rating=5, text="Хорошая плёнка", **fields):
    return SourceReview(
        external_id=external_id, rating=rating, posted_at=DAY, product_id=None, product_title="Плёнка", text=text, **fields,
    )


def feedback(**fields):
    return {
        "id": "a1", "text": " Отлично ", "pros": "", "cons": "Нет!", "productValuation": 5,
        "createdDate": "2026-12-01T10:00:00Z", "productDetails": {"nmId": 77, "productName": "Плёнка"},
        "childFeedbackId": None, "userName": "Иван", **fields,
    }


def avito_review(**fields):
    return {
        "id": 5, "score": 5, "stage": "done", "createdAt": 1796000000, "text": "Супер", "sender": {"name": "Иван"},
        "item": {"id": 900, "title": "Плёнка для порогов Geely Tugella (2019"}, **fields,
    }


class SaveReviewsTests(TestCase):
    def test_creates_once_and_updates_changed_review(self):
        self.assertEqual(save_reviews("wb", [incoming()]), {"created": 1, "updated": 0, "deleted": 0})
        self.assertEqual(save_reviews("wb", [incoming()]), {"created": 0, "updated": 0, "deleted": 0})
        self.assertEqual(save_reviews("wb", [incoming(rating=2)]), {"created": 0, "updated": 1, "deleted": 0})
        self.assertEqual(Review.objects.get().rating, 2)

    def test_review_without_text_is_not_stored(self):
        save_reviews("wb", [incoming(text="")])
        self.assertFalse(Review.objects.exists())

    def test_suspicious_review_waits_and_approval_survives_sync(self):
        review = incoming(text="Звоните 89001234567")
        save_reviews("wb", [review])
        self.assertEqual(Review.objects.get().status, Review.CHECK)
        Review.objects.update(status=Review.PUBLISHED)
        save_reviews("wb", [review])
        self.assertEqual(Review.objects.get().status, Review.PUBLISHED)
        save_reviews("wb", [incoming(text="Пишите 89007654321")])
        self.assertEqual(Review.objects.get().status, Review.CHECK)

    def test_hidden_review_stays_hidden_after_text_change(self):
        save_reviews("wb", [incoming()])
        Review.objects.update(status=Review.HIDDEN)
        save_reviews("wb", [incoming(text="Новый текст")])
        self.assertEqual(Review.objects.get().status, Review.HIDDEN)

    def test_removed_on_marketplace_is_deleted_only_for_that_source(self):
        save_reviews("avito", [incoming("1")])
        save_reviews("wb", [incoming("1"), incoming("2"), incoming("3")])
        self.assertEqual(save_reviews("wb", [incoming("1"), incoming("2")])["deleted"], 1)
        self.assertEqual(Review.objects.count(), 3)

    def test_mass_disappearance_keeps_reviews(self):
        save_reviews("wb", [incoming("1"), incoming("2"), incoming("3")])
        with self.assertLogs("reviews.sync", "ERROR"):
            self.assertEqual(save_reviews("wb", [])["deleted"], 0)
        self.assertEqual(Review.objects.count(), 3)


class SourcesTests(TestCase):
    @patch("reviews.sources.FeedbacksWB.get_all")
    def test_wildberries_matches_product_and_drops_empty_cons_and_replaced_review(self, get_all):
        item = product("Плёнка")
        WBData.objects.create(product=item, offer_id="x", wb_id=77)
        get_all.return_value = [
            feedback(), feedback(id="a2", childFeedbackId="a1"),
            feedback(id="a3", cons="Нет инструкции", productDetails={"nmId": 1, "productName": "Чужое"}),
        ]
        first, second = wildberries_reviews()
        self.assertEqual((first.product_id, first.text, first.cons), (item.pk, "Отлично", ""))
        self.assertEqual((second.product_id, second.cons), (None, "Нет инструкции"))
        self.assertFalse(hasattr(first, "user_name"))

    @patch("reviews.sources.AvitoExchange.get_ad_ids")
    @patch("reviews.sources.AvitoExchange.get_reviews")
    def test_avito_matches_by_1c_code_then_by_unique_title(self, get_reviews, get_ad_ids):
        by_code = product("Другое название")
        by_title = product("Плёнка для порогов Geely Tugella (2019-2024)")
        product("Камеры Kia Rio в.1")
        product("Камеры Kia Rio в.2")
        get_reviews.return_value = [
            avito_review(), avito_review(id=6, item={"id": 901, "title": "Что угодно"}),
            avito_review(id=7, item={"id": 902, "title": "Камеры Kia Rio"}), avito_review(id=8, stage="fell_through"),
            avito_review(id=9, item=None),
        ]
        get_ad_ids.return_value = {"900": "старый код", "901": by_code.code_1C}
        reviews = {review.external_id: review.product_id for review in avito_reviews()}
        self.assertEqual(reviews, {"5": by_title.pk, "6": by_code.pk, "7": None, "9": None})

    @patch("src.lekala_class.class_marketplace.WB.FeedbacksWB._request", return_value=None)
    def test_failed_source_keeps_its_reviews_and_does_not_stop_the_other(self, _request):
        save_reviews("wb", [incoming()])
        with (
            patch("reviews.sources.AvitoExchange.get_reviews", return_value=[avito_review()]),
            patch("reviews.sources.AvitoExchange.get_ad_ids", return_value={}),
            self.assertLogs("reviews.tasks", "ERROR"),
        ):
            result = sync_reviews()
        self.assertEqual(result["wb"], "error")
        self.assertEqual(result["avito"]["created"], 1)
        self.assertEqual(Review.objects.filter(source="wb").count(), 1)
