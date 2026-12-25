import io
from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from blog import images, publishing
from blog.images import ImageError, store_image
from blog.models import Article, ArticleImage
from blog.tasks import cleanup_article_images

from .base import BlogTestCase, photo_file


class StoreImageTests(BlogTestCase):
    def setUp(self):
        super().setUp()
        self.article = Article.objects.create()

    def test_large_photo_is_resized(self):
        record = store_image(self.article, photo_file((3000, 2000)))
        self.assertEqual((record.width, record.height), (1920, 1280))
        with Image.open(record.image.path) as full:
            self.assertEqual((full.format, full.size), ("JPEG", (1920, 1280)))
        self.assertRegex(
            record.image.name, rf"^blog/{self.article.pk}/[0-9a-f]{{32}}\.jpg$"
        )

    def test_small_photo_is_not_enlarged(self):
        record = store_image(self.article, photo_file((300, 200)))
        self.assertEqual((record.width, record.height), (300, 200))

    def test_exif_rotation_is_applied_and_location_is_removed(self):
        exif = Image.Exif()
        exif[0x0112] = 6
        exif.get_ifd(0x8825)[1] = "N"
        record = store_image(self.article, photo_file((1000, 500), exif=exif))
        self.assertEqual((record.width, record.height), (500, 1000))
        with Image.open(record.image.path) as result:
            self.assertEqual(dict(result.getexif()), {})

    def test_transparent_png_gets_white_background(self):
        record = store_image(self.article, photo_file((50, 50), "a.png", "PNG", "RGBA"))
        with Image.open(record.image.path) as result:
            self.assertEqual(result.getpixel((25, 25)), (255, 255, 255))

    def test_phone_mpo_and_webp_are_accepted(self):
        frame = Image.new("RGB", (60, 40), "blue")
        buffer = io.BytesIO()
        frame.save(buffer, "MPO", save_all=True, append_images=[frame])
        self.assertEqual(
            store_image(
                self.article, SimpleUploadedFile("p.jpg", buffer.getvalue())
            ).width,
            60,
        )
        self.assertEqual(
            store_image(self.article, photo_file((60, 40), "p.webp", "WEBP")).width, 60
        )

    def test_rejects_wrong_files(self):
        broken_png = photo_file((90, 90), "a.png", "PNG").read()[:60]
        for file in (
            None,
            SimpleUploadedFile("photo.jpg", b"<script>alert(1)</script>"),
            SimpleUploadedFile("photo.png", broken_png),
            photo_file((10, 10), "a.gif", "GIF"),
        ):
            with self.assertRaises(ImageError):
                store_image(self.article, file)
        with (
            mock.patch.object(images, "MAX_FILE_SIZE", 10),
            self.assertRaises(ImageError),
        ):
            store_image(self.article, photo_file((10, 10)))
        with mock.patch.object(images, "MAX_PIXELS", 99), self.assertRaises(ImageError):
            store_image(self.article, photo_file((10, 10)))
        self.assertEqual(ArticleImage.objects.count(), 0)

    def test_files_are_deleted_with_article(self):
        record = store_image(self.article, photo_file((60, 40)))
        storage, name = record.image.storage, record.image.name
        self.assertTrue(storage.exists(name))
        with self.captureOnCommitCallbacks(execute=True):
            self.article.delete()
        self.assertFalse(storage.exists(name))


class CleanupTests(BlogTestCase):
    def test_removes_only_old_unused_photos(self):
        article = self.make_article()
        live, drafted, draft_cover, unused, fresh = (
            store_image(article, photo_file((60, 40))) for _ in range(5)
        )

        def photo(image):
            return {"id": f"i{image.pk}", "type": "photo", "data": {"image": image.pk}}

        text = {"id": "t", "type": "paragraph", "data": {"text": "Текст"}}
        article = publishing.save_draft(
            article.pk, {"blocks": [text, photo(live)]}, article.revision, self.editor
        )
        article = publishing.publish(article.pk, article.revision, self.editor)
        article = publishing.save_draft(
            article.pk,
            {"blocks": [text, photo(drafted)], "cover": draft_cover.pk},
            article.revision,
            self.editor,
        )
        ArticleImage.objects.exclude(pk=fresh.pk).update(
            created_at=timezone.now() - timedelta(days=8)
        )

        self.assertEqual(cleanup_article_images(), 0)
        # Из статьи фото могли убрать только что: неделя идёт и от последней правки.
        for days, removed in ((6, 0), (8, 1)):
            Article.objects.filter(pk=article.pk).update(
                updated_at=timezone.now() - timedelta(days=days)
            )
            self.assertEqual(cleanup_article_images(), removed)
        self.assertEqual(
            set(ArticleImage.objects.values_list("pk", flat=True)),
            {article.cover_id, live.pk, drafted.pk, draft_cover.pk, fresh.pk},
        )
        self.assertFalse(ArticleImage.objects.filter(pk=unused.pk).exists())
