import uuid

from django.test import SimpleTestCase, TestCase

from vehicles.models import CarModel, Generation, Make
from vehicles.naming import format_years, render_site_name
from vehicles.slugs import unique_slug

TEMPLATE = "Бронеплёнка для оклейки фар {make} {model} ({generation}) ({years})"


class YearsTest(SimpleTestCase):
    def test_years(self):
        self.assertEqual(format_years(2024, 2026, True), "2024-")
        self.assertEqual(format_years(2015, 2022, False), "2015-2022")
        self.assertEqual(format_years(2026, 2026, False), "2026")


class RenderTest(SimpleTestCase):
    def test_render_tz_examples(self):
        self.assertEqual(
            render_site_name(TEMPLATE, make="AITO", model="M5", generation="I рестайлинг",
                             year_from=2024, year_to=2026, in_production=True),
            "Бронеплёнка для оклейки фар AITO M5 (I рестайлинг) (2024-)",
        )
        self.assertEqual(
            render_site_name(TEMPLATE, make="LADA", model="XRAY", generation="I",
                             year_from=2015, year_to=2022, in_production=False),
            "Бронеплёнка для оклейки фар LADA XRAY (I) (2015-2022)",
        )

    def test_year_to_empty_in_production(self):
        self.assertEqual(
            render_site_name("{yearFrom}-{yearTo}", make="", model="", generation="",
                             year_from=2024, year_to=2026, in_production=True),
            "2024-",
        )
        self.assertEqual(
            render_site_name("{yearFrom}-{yearTo}", make="", model="", generation="",
                             year_from=2015, year_to=2022, in_production=False),
            "2015-2022",
        )

    def test_unknown_placeholder_kept(self):
        self.assertEqual(
            render_site_name("{modle} {make}", make="AITO", model="M5", generation="I",
                             year_from=2024, year_to=2026, in_production=True),
            "{modle} AITO",
        )


class SlugTest(TestCase):
    def test_slugs(self):
        self.assertEqual(unique_slug(Make, "ВАЗ (LADA)"), "vaz-lada")
        make = Make.objects.create(name="ВАЗ (LADA)", slug="vaz-lada")
        self.assertEqual(unique_slug(Make, "ВАЗ (LADA)"), "vaz-lada-2")
        car_model = CarModel.objects.create(make=make, name="XRAY", slug="xray")
        self.assertEqual(unique_slug(Generation, "I рестайлинг", car_model=car_model), "i-restayling")
        Generation.objects.create(uuid_1C=uuid.uuid4(), car_model=car_model, name="I рестайлинг",
                                  year_from=2024, year_to=2026, years="2024-", slug="i-restayling")
        other = CarModel.objects.create(make=make, name="Vesta", slug="vesta")
        self.assertEqual(unique_slug(Generation, "I рестайлинг", car_model=other), "i-restayling")

    def test_empty_slug_fallback(self):
        self.assertEqual(unique_slug(Make, "()"), "x")

    def test_transliteration(self):
        self.assertEqual(unique_slug(Make, "Щука Жёлтая Хюндай Ёж"), "shchuka-zheltaya-khyunday-ezh")
