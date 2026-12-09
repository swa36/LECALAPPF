from datetime import date

from django.test import SimpleTestCase

from onec_stub.cars import parse_car
from vehicles.naming import render_site_name


class ParseCarTest(SimpleTestCase):
    def test_parse_restyling(self):
        c = parse_car("Плёнка для оклейки фар BMW 5-series (VII) (FL 2020-2023)", "BMW")
        self.assertEqual((c.make, c.model, c.generation, c.year_from, c.year_to, c.in_production),
                         ("BMW", "5-series", "VII рестайлинг", 2020, 2023, False))
        self.assertEqual(c.prefix, "Плёнка для оклейки фар ")

    def test_parse_in_production(self):
        c = parse_car("Бронеплёнка на камеры Volga K50 (I) (2026-)", "VOLGA")
        self.assertEqual((c.make, c.model, c.generation, c.year_from, c.in_production), ("Volga", "K50", "I", 2026, True))
        self.assertEqual(c.year_to, date.today().year)

    def test_parse_no_generation_group(self):
        c = parse_car("Плёнка на уголки передних крыльев Volkswagen T-Roc (2018-)", "VOLKSWAGEN")
        self.assertEqual((c.model, c.generation, c.year_from), ("T-Roc", "", 2018))

    def test_parse_suffix_kept(self):
        c = parse_car("Плёнка для защиты кромки крыши Zeekr 007 (I) (2023-) в.2", "ZEEKR")
        self.assertEqual((c.model, c.suffix), ("007", " в.2"))

    def test_parse_none(self):
        self.assertIsNone(parse_car("Бронепленка мультимедиа Toyota Land Cruiser 200 МАТ в.1", "TOYOTA"))
        self.assertIsNone(parse_car("Плёнка для стоек лобового стекла Mercedes-Benz E-class (IV)", "MERCEDES-BENZ"))
        self.assertIsNone(parse_car("Плёнка для оклейки фар BMW X5 (IV) (2018-2023)", "AUDI"))
        self.assertIsNone(parse_car("Плёнка для оклейки фар BMW X5 (IV) (2018-2023)", None))

    def test_template_roundtrip(self):
        for name, hint in [
            ("Плёнка для оклейки фар Hyundai Santa Fe (III) (2015-2018)", "HYUNDAI"),
            ("Бронепленка мультимедиа Audi Q5 (II) (FY) (2017-2024) в.2", "AUDI"),
            ("Бронепленка мультимедиа Hyundai Tucson (2020-2024) в.1 МАТ", "HYUNDAI"),
            ("Плёнка для лючка бензобака Exeed RX (I) (2023-)", "EXEED"),
        ]:
            c = parse_car(name, hint)
            rendered = render_site_name(c.template, make=c.make, model=c.model, generation=c.generation,
                                        year_from=c.year_from, year_to=c.year_to, in_production=c.in_production)
            self.assertEqual(rendered, name)
