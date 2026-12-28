import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from PIL import Image

from blog.models import Article

from .base import CatalogCase


def write_jpg(path: Path, color: str = "navy"):
    Image.new("RGB", (64, 36), color).save(path, "JPEG")


class ImportArticlesCommandTests(CatalogCase):
    def _make_package(self, root: Path, title: str = "Защита салона плёнкой 165 мкм") -> Path:
        article_dir = root / "01-test"
        article_dir.mkdir(parents=True, exist_ok=True)
        write_jpg(article_dir / "cover.jpg", "blue")
        write_jpg(article_dir / "photo1.jpg", "gray")
        manifest = {
            "title": title,
            "description": "Краткое описание для карточки и поиска.",
            "cover": "cover.jpg",
            "for_all": False,
            "category_slugs": [self.salon.slug],
            "blocks": [
                {"id": "p1", "type": "paragraph", "data": {"text": "Вводный <b>текст</b>."}},
                {"id": "h1", "type": "header", "data": {"text": "Заголовок", "level": 2}},
                {"id": "img1", "type": "photo", "data": {"file": "photo1.jpg", "caption": "Подпись фото"}},
                {"id": "w1", "type": "warning", "data": {"text": "Важный совет."}},
            ],
        }
        (article_dir / "article.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        return root

    def test_dry_run_does_not_write_to_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = self._make_package(Path(tmp))
            out = StringIO()
            call_command("import_articles", str(package), stdout=out)
        self.assertEqual(Article.objects.count(), 0)
        self.assertIn("Режим проверки", out.getvalue())

    def test_apply_creates_draft_with_images_and_skips_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = self._make_package(Path(tmp))
            out = StringIO()
            call_command("import_articles", str(package), apply=True, author=self.editor.username, stdout=out)

            self.assertEqual(Article.objects.count(), 1)
            article = Article.objects.get()
            self.assertEqual(article.status, Article.DRAFT)
            self.assertEqual(article.working_title, "Защита салона плёнкой 165 мкм")
            self.assertEqual(article.images.count(), 2)
            self.assertIsNotNone(article.draft["cover"])
            self.assertEqual(article.draft["categories"], [self.salon.pk])
            photo_blocks = [b for b in article.draft["blocks"] if b["type"] == "photo"]
            self.assertEqual(len(photo_blocks), 1)
            self.assertEqual(photo_blocks[0]["data"]["caption"], "Подпись фото")

            # Повторный запуск без --force пропускает дубль.
            out_second = StringIO()
            call_command("import_articles", str(package), apply=True, stdout=out_second)
            self.assertEqual(Article.objects.count(), 1)
            self.assertIn("Пропуск", out_second.getvalue())

    def test_apply_publish_creates_live_article(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = self._make_package(Path(tmp), title="Датчики парковки")
            call_command("import_articles", str(package), apply=True, publish=True, stdout=StringIO())

        article = Article.objects.get()
        self.assertEqual(article.status, Article.PUBLISHED)
        self.assertEqual(article.slug, "datchiki-parkovki")
        self.assertIsNotNone(article.cover_id)
        self.assertEqual(list(article.categories.values_list("pk", flat=True)), [self.salon.pk])

    def test_publish_without_apply_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = self._make_package(Path(tmp))
            with self.assertRaises(CommandError):
                call_command("import_articles", str(package), publish=True)
