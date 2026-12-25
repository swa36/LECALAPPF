import json

from django.contrib.auth.models import User
from django_celery_beat.models import PeriodicTask
from rest_framework.test import APIClient

from blog.models import Article

from .base import TEXT, CatalogCase, photo_file, product_block

ROOT = "/api/v1/blog/editor/"
ME = "/api/v1/account/me/"


class EditorTests(CatalogCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_login(self.editor)

    def call(self, method, path, data=None, status=200, **options):
        response = getattr(self.client, method)(ROOT + path, data, **{"format": "json", **options})
        self.assertEqual(response.status_code, status, response.content)
        return response.json() if response.content else None

    def test_permissions(self):
        article = self.publish()
        methods = {
            "get": ["articles/", "articles/{}/", "articles/{}/preview/", "products/", "cars/", "categories/", "video/"],
            "post": ["articles/", "coverage/"] + [
                f"articles/{{}}/{action}/" for action in ("publish", "discard", "unpublish", "images")
            ],
            "patch": ["articles/{}/"],
            "delete": ["articles/{}/"],
        }
        buyer = User.objects.create_user("buyer@example.ru", password="x")
        staff = User.objects.create_user("staff@example.ru", password="x", is_staff=True)
        for user, code in ((None, 401), (buyer, 403), (staff, 403)):
            self.client.logout()
            if user:
                self.client.force_login(user)
                self.assertFalse(self.client.get(ME).json()["can_edit_articles"])
            for method, paths in methods.items():
                for path in paths:
                    with self.subTest(user=user, method=method, path=path):
                        self.call(method, path.format(article.pk), status=code)
        self.assertEqual(Article.objects.get().revision, article.revision)

    def test_superuser_needs_no_group(self):
        self.client.force_login(User.objects.create_superuser("boss@example.ru", password="x"))
        self.assertTrue(self.client.get(ME).json()["can_edit_articles"])
        self.call("post", "articles/", status=201)

    def test_csrf_is_required(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.editor)
        self.assertEqual(client.post(ROOT + "articles/").status_code, 403)

    def test_from_new_article_to_published(self):
        self.assertTrue(self.client.get(ME).json()["can_edit_articles"])
        article = self.call("post", "articles/", status=201)
        url = f"articles/{article['id']}/"
        image = self.call("post", url + "images/", {"image": photo_file()}, status=201, format="multipart")
        data = {"title": "Статья", "cover": image["id"], "products": [self.linked.pk], "blocks": [TEXT]}
        state = self.call("patch", url, {**data, "revision": article["revision"]})
        self.assertEqual(self.call("patch", url, {**data, "revision": article["revision"]}), state)
        conflict = self.call("patch", url, {**data, "title": "Старая", "revision": article["revision"]}, status=409)
        self.assertEqual(conflict, {"code": "revision_conflict", "revision": state["revision"]})

        preview = self.call("get", url + "preview/")
        self.assertEqual(preview["title"], "Статья")
        self.assertTrue(preview["seo"]["noindex"])

        self.call("post", url + "publish/", {"revision": state["revision"]})
        self.call("post", url + "publish/", {"revision": state["revision"]}, status=409)
        live = self.call("get", url)
        self.assertTrue(live["published"])
        self.assertEqual(live["products"], [self.linked.pk])
        self.assertEqual(live["items"][0]["article"], self.linked.article_1C)
        self.call("delete", url, {"revision": live["revision"]}, status=400)
        self.call("post", url + "unpublish/", {"revision": live["revision"]})

    def test_errors_are_readable(self):
        article = self.call("post", "articles/", status=201)
        url = f"articles/{article['id']}/"
        self.assertEqual(
            set(self.call("post", url + "publish/", {"revision": 0}, status=400)["errors"]),
            {"title", "cover", "blocks"},
        )
        self.assertIn("status", self.call("patch", url, {"title": "Без номера"}, status=400)["errors"])
        self.assertIn("image", self.call("post", url + "images/", {}, status=400, format="multipart")["errors"])
        self.assertIn("video", self.call("get", "video/?url=https://dzen.ru/a", status=400)["errors"])
        self.call("get", "articles/999999/", status=404)

    def test_broken_characters_do_not_stop_autosave(self):
        article = self.make_article()
        block = {"id": "t", "type": "paragraph", "data": {"text": "Те\0кст\ud83d"}}
        response = self.client.patch(
            f"{ROOT}articles/{article.pk}/",
            json.dumps({"revision": article.revision, "title": "За\0головок\ud83d", "blocks": [block]}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        article.refresh_from_db()
        self.assertEqual(article.draft["title"], "Заголовок")
        self.assertEqual(article.draft["blocks"][0]["data"]["text"], "Текст")

    def test_archived_product_can_be_removed_by_editor(self):
        article = self.publish(blocks=[TEXT, product_block(self.archived)])
        self.assertEqual(self.call("get", f"articles/{article.pk}/")["items"][0]["id"], self.archived.pk)

    def test_search_cars(self):
        for word, label in (
            ("bmw", "BMW, все модели"), ("бмв", "BMW, все модели"), ("X5 bmw", "BMW X5, все поколения"),
            ("g05", f"BMW X5 G05 {self.generation.years}"),
        ):
            with self.subTest(word=word):
                self.assertEqual(self.call("get", "cars/", {"word": word}, format=None)[0]["label"], label)
        self.assertEqual(self.call("get", "cars/"), [])

    def test_search_categories_offers_only_kinds(self):
        labels = [row["label"] for row in self.call("get", "categories/")]
        self.assertEqual(labels, [self.edge.name, self.salon.name, self.glass.name])
        self.assertEqual(
            [row["id"] for row in self.call("get", "categories/", {"word": "Кромка"}, format=None)], [self.edge.pk],
        )
        self.assertEqual(self.call("get", "categories/", {"word": "bmw"}, format=None), [])

    def test_search_products(self):
        def found(word):
            return [row["id"] for row in self.call("get", "products/", {"word": word}, format=None)]

        self.assertEqual(found("x5 салон"), [self.linked.pk])
        self.assertEqual(found(self.lada.article_1C), [self.lada.pk])
        self.assertEqual(found("Архивный"), [])

    def test_coverage(self):
        self.assertEqual(self.call("post", "coverage/", {"makes": [self.bmw.pk]})["count"], 3)
        self.call("post", "coverage/", {"makes": ["x"]}, status=400)

    def test_delete_draft(self):
        draft = self.make_article()
        self.call("delete", f"articles/{draft.pk}/", {"revision": draft.revision - 1}, status=409)
        self.call("delete", f"articles/{draft.pk}/", {"revision": draft.revision}, status=204)
        self.assertFalse(Article.objects.exists())

    def test_discard(self):
        live = self.publish()
        url = f"articles/{live.pk}/"
        edited = self.call("patch", url, {"revision": live.revision, "title": "Правка"})
        restored = self.call("post", url + "discard/", {"revision": edited["revision"]})
        self.assertEqual(restored["title"], "Статья")
        self.assertFalse(restored["has_draft"])
        # По дате изменения редактор отличает публикацию от отмены правок, если ответ потерялся.
        self.assertEqual(restored["modified_at"], edited["modified_at"])
        edited = self.call("patch", url, {"revision": restored["revision"], "title": "Правка"})
        published = self.call("post", url + "publish/", {"revision": edited["revision"]})
        self.assertGreater(published["modified_at"], edited["modified_at"])

    def test_cleanup_is_scheduled(self):
        self.assertTrue(PeriodicTask.objects.get(task="blog.cleanup_article_images").enabled)
