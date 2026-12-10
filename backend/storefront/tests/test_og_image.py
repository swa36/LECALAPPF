import os
from io import BytesIO
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from catalog.models import Images
from storefront.og_image import MAX_BYTES, og_image_url, render_og_jpeg
from storefront.tests.factories import MediaMixin, category, image_file, link, product


def png(size, color, mode="RGB"):
    with BytesIO() as buffer:
        Image.new(mode, size, color).save(buffer, format="PNG")
        return buffer.getvalue()


def rendered(data):
    image = Image.open(BytesIO(data))
    image.load()
    return image


def near(pixel, expected, tolerance=3):
    return all(abs(a - b) <= tolerance for a, b in zip(pixel, expected))


class RenderTests(TestCase):
    def test_render_size_and_format(self):
        data = render_og_jpeg(Image.open(BytesIO(png((1600, 900), "red"))))
        image = rendered(data)

        self.assertEqual(image.format, "JPEG")
        self.assertEqual(image.size, (1200, 630))
        self.assertLessEqual(len(data), 300 * 1024)

    def test_render_keeps_whole_photo(self):
        image = rendered(render_og_jpeg(Image.open(BytesIO(png((1000, 1000), (200, 30, 30))))))

        self.assertTrue(near(image.getpixel((2, 315)), (255, 255, 255)))
        self.assertTrue(near(image.getpixel((1197, 315)), (255, 255, 255)))
        self.assertTrue(near(image.getpixel((600, 315)), (200, 30, 30)))
        self.assertTrue(near(image.getpixel((600, 2)), (200, 30, 30)))

    def test_render_transparent_on_white(self):
        source = Image.open(BytesIO(png((400, 400), (0, 0, 0, 0), "RGBA")))

        image = rendered(render_og_jpeg(source))

        self.assertTrue(near(image.getpixel((600, 5)), (255, 255, 255)))
        self.assertTrue(near(image.getpixel((600, 315)), (255, 255, 255)))


class UrlTests(MediaMixin, TestCase):
    def make_photo(self, data=None):
        film = product("Плёнка")
        photo = Images.objects.create(
            product=film, filename="a.png", main=True,
            image=ContentFile(data or png((800, 800), "green"), name="a.png"),
        )
        return photo

    def test_url_cached(self):
        photo = self.make_photo()

        first = og_image_url(photo.image)
        path = default_storage.path(first.removeprefix("/media/"))
        mtime = os.stat(path).st_mtime_ns
        second = og_image_url(photo.image)

        self.assertTrue(first.startswith("/media/og/") and first.endswith(".jpg"))
        self.assertEqual(first, second)
        self.assertEqual(os.stat(path).st_mtime_ns, mtime)
        self.assertEqual(len(default_storage.listdir("og")[1]), 1)

    def test_no_temp_files_left(self):
        photo = self.make_photo()

        og_image_url(photo.image)

        names = default_storage.listdir("og")[1]
        self.assertEqual(len(names), 1)
        self.assertFalse([name for name in names if name.startswith(".tmp-")])

    def test_warns_when_still_too_big(self):
        photo = self.make_photo()

        with mock.patch("storefront.og_image.render_og_jpeg", return_value=b"x" * (MAX_BYTES + 1)):
            with self.assertLogs("storefront.og_image", level="WARNING") as logs:
                url = og_image_url(photo.image)

        self.assertIsNotNone(url)
        self.assertIn(photo.image.name, "\n".join(logs.output))

    def test_url_changes_with_source(self):
        photo = self.make_photo()
        first = og_image_url(photo.image)

        path = default_storage.path(photo.image.name)
        with open(path, "wb") as handle:
            handle.write(png((800, 800), "blue"))
        os.utime(path, (1_900_000_000, 1_900_000_000))

        self.assertNotEqual(og_image_url(photo.image), first)

    def test_missing_or_broken_source_is_none(self):
        photo = self.make_photo()
        path = default_storage.path(photo.image.name)
        with open(path, "wb") as handle:
            handle.write(b"not an image")
        with self.assertLogs("storefront.og_image", level="WARNING"):
            self.assertIsNone(og_image_url(photo.image))

        os.remove(path)
        with self.assertLogs("storefront.og_image", level="WARNING"):
            self.assertIsNone(og_image_url(photo.image))


class ApiSeoImageTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.api = APIClient()

    def seo(self, path):
        response = self.api.get(f"/api/v1{path}")
        self.assertEqual(response.status_code, 200)
        return response.json()["seo"]

    def assertOg(self, value):
        self.assertTrue(value.startswith("/media/og/") and value.endswith(".jpg"), value)

    def og_of(self, field_file):
        return og_image_url(field_file)

    def test_product_seo_image(self):
        with_photo = product("С фото", images=2)
        without = product("Без фото")

        self.assertEqual(
            self.seo(f"/products/{with_photo.slug}/")["image"],
            self.og_of(with_photo.images.get(main=True).image),
        )
        self.assertOg(self.seo(f"/products/{with_photo.slug}/")["image"])
        self.assertIsNone(self.seo(f"/products/{without.slug}/")["image"])

    def test_link_seo_image_prefers_link_photo(self):
        film = product("Плёнка", images=1)
        with_photo = link(film, images=2)
        bare_film = product("Плёнка 2", images=1)
        bare = link(bare_film, generation="II")
        main_link_photo = with_photo.images.get(is_main=True)

        self.assertEqual(
            self.seo(f"/cars/aito/m5/i/{film.slug}/")["image"], self.og_of(main_link_photo.image),
        )
        self.assertEqual(
            self.seo(f"/cars/aito/m5/ii/{bare_film.slug}/")["image"],
            self.og_of(bare_film.images.get(main=True).image),
        )
        self.assertIsNotNone(bare)

    def test_generation_and_model_seo_image(self):
        film = product("Плёнка")
        old = link(film, generation="I", year_from=2020, year_to=2022, generation_images=1)
        newest_without = link(film, generation="III", year_from=2026, year_to=2027)
        new = link(film, generation="II", year_from=2023, year_to=2025, generation_images=2)
        self.assertIsNotNone(newest_without)

        new_main = new.generation.images.get(is_main=True)
        old_main = old.generation.images.get(is_main=True)

        self.assertEqual(self.seo("/cars/aito/m5/ii/")["image"], self.og_of(new_main.image))
        self.assertEqual(self.seo("/cars/aito/m5/i/")["image"], self.og_of(old_main.image))
        self.assertEqual(self.seo("/cars/aito/m5/")["image"], self.og_of(new_main.image))

    def test_make_category_page_seo_image_none(self):
        from pages.models import StaticPage

        film = product("Плёнка", images=1, category=category("Раздел"))
        link(film, generation_images=1)

        self.assertIsNone(self.seo("/cars/aito/")["image"])
        self.assertIsNone(self.seo(f"/categories/{film.category.slug_path}/")["image"])
        page = StaticPage.objects.filter(is_published=True).first()
        self.assertIsNotNone(page)
        self.assertIsNone(self.seo(f"/pages/{page.slug}/")["image"])


class VehiclePhotoSeoImageTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.film = product("Плёнка")

    def seo(self, path):
        return self.api.get(f"/api/v1{path}").json()["seo"]

    def attach(self, owner, name):
        owner.photo = image_file(f"{name}.png")
        owner.save()
        return og_image_url(owner.photo)

    def fitment(self, **kwargs):
        item = link(self.film, **kwargs)
        return item.generation.car_model.make, item.generation.car_model, item.generation

    def test_make_with_and_without_photo(self):
        make, _, _ = self.fitment(generation_images=1)
        self.assertIsNone(self.seo("/cars/aito/")["image"])

        expected = self.attach(make, "make")

        self.assertIsNotNone(expected)
        self.assertEqual(self.seo("/cars/aito/")["image"], expected)

    def test_model_chain(self):
        make, model, generation = self.fitment()
        self.assertIsNone(self.seo("/cars/aito/m5/")["image"])

        make_og = self.attach(make, "make")
        self.assertEqual(self.seo("/cars/aito/m5/")["image"], make_og)

        gen_image = generation.images.create(
            file_uuid="6b3c1c2a-0000-4000-8000-000000000001", order=1, is_main=True,
            image=image_file("g.webp", "WEBP"),
        )
        gen_og = og_image_url(gen_image.image)
        self.assertEqual(self.seo("/cars/aito/m5/")["image"], gen_og)

        model_og = self.attach(model, "model")
        self.assertEqual(self.seo("/cars/aito/m5/")["image"], model_og)

    def test_generation_chain(self):
        make, model, generation = self.fitment()
        self.assertIsNone(self.seo("/cars/aito/m5/i/")["image"])

        make_og = self.attach(make, "make")
        self.assertEqual(self.seo("/cars/aito/m5/i/")["image"], make_og)

        model_og = self.attach(model, "model")
        self.assertEqual(self.seo("/cars/aito/m5/i/")["image"], model_og)

        gen_image = generation.images.create(
            file_uuid="6b3c1c2a-0000-4000-8000-000000000002", order=1, is_main=True,
            image=image_file("g.webp", "WEBP"),
        )
        self.assertEqual(self.seo("/cars/aito/m5/i/")["image"], og_image_url(gen_image.image))


class SeoImageFallThroughTests(MediaMixin, TestCase):
    """Битое фото не превращает превью в логотип, пока есть следующее фото."""

    def setUp(self):
        super().setUp()
        self.api = APIClient()

    def seo_image(self, path):
        response = self.api.get(f"/api/v1{path}")
        self.assertEqual(response.status_code, 200)
        return response.json()["seo"]["image"]

    def break_photo(self, photo):
        with open(default_storage.path(photo.image.name), "wb") as handle:
            handle.write(b"not an image")

    def test_product_skips_broken_main_photo(self):
        film = product("Плёнка", images=2)
        main = film.images.get(main=True)
        other = film.images.get(main=False)
        self.break_photo(main)

        with self.assertLogs("storefront.og_image", level="WARNING"):
            image = self.seo_image(f"/products/{film.slug}/")
        self.assertEqual(image, og_image_url(other.image))

    def test_link_skips_broken_link_photos_then_product_main(self):
        film = product("Плёнка", images=2)
        fitment = link(film, images=2)
        link_main = fitment.images.get(is_main=True)
        link_other = fitment.images.get(is_main=False)
        self.break_photo(link_main)

        with self.assertLogs("storefront.og_image", level="WARNING"):
            image = self.seo_image(f"/cars/aito/m5/i/{film.slug}/")
        self.assertEqual(image, og_image_url(link_other.image))

        self.break_photo(link_other)
        with self.assertLogs("storefront.og_image", level="WARNING"):
            image = self.seo_image(f"/cars/aito/m5/i/{film.slug}/")
        self.assertEqual(image, og_image_url(film.images.get(main=True).image))

    def test_all_photos_broken_gives_none(self):
        film = product("Плёнка", images=2)
        for photo in film.images.all():
            self.break_photo(photo)

        with self.assertLogs("storefront.og_image", level="WARNING"):
            self.assertIsNone(self.seo_image(f"/products/{film.slug}/"))
