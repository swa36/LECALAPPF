from django.test import SimpleTestCase

from storefront.seo_text import (
    category_heading, category_seo, category_title, make_tokens, plural, truncate_words, vehicle_seo,
)


class PluralTests(SimpleTestCase):
    def test_russian_rules(self):
        forms = ("позиция", "позиции", "позиций")
        expected = {
            1: "позиция", 2: "позиции", 5: "позиций", 11: "позиций",
            21: "позиция", 22: "позиции", 25: "позиций", 111: "позиций",
        }
        for number, word in expected.items():
            with self.subTest(number=number):
                self.assertEqual(plural(number, *forms), word)


class TruncateWordsTests(SimpleTestCase):
    def test_short_text_is_kept(self):
        self.assertEqual(truncate_words("  Короткий текст ", 160), "Короткий текст")

    def test_cut_at_word_boundary(self):
        self.assertEqual(truncate_words("один два три", 8), "один два")
        self.assertEqual(truncate_words("один два три", 7), "один")

    def test_cut_exactly_before_space(self):
        self.assertEqual(truncate_words("один два три", 9), "один два")


class VehicleSeoTests(SimpleTestCase):
    def test_generation(self):
        self.assertEqual(vehicle_seo("generation", "AITO M5 I 2023–2026", 12), {
            "title": "Лекала PPF для AITO M5 I 2023–2026",
            "description": "Готовые лекала для оклейки AITO M5 I 2023–2026 полиуретановой плёнкой: "
                           "12 позиций. В наличии, доставка по России.",
        })

    def test_model(self):
        self.assertEqual(vehicle_seo("model", "AITO M5", 30)["description"],
                         "Готовые лекала для оклейки AITO M5 полиуретановой плёнкой: "
                         "все поколения, 30 позиций. В наличии, доставка по России.")

    def test_make(self):
        seo = vehicle_seo("make", "AITO", 40, models=3)
        self.assertEqual(seo["title"], "Лекала PPF для AITO")
        self.assertEqual(seo["description"],
                         "Готовые лекала для оклейки AITO полиуретановой плёнкой: "
                         "3 модели, 40 позиций. В наличии, доставка по России.")

    def test_long_name_title_is_the_name_cut_to_60(self):
        name = " ".join(["Длинное"] * 9)[:70]
        seo = vehicle_seo("generation", name, 1)
        self.assertEqual(seo["title"], truncate_words(name, 60))
        self.assertLessEqual(len(seo["title"]), 60)
        self.assertNotIn("Лекала PPF для", seo["title"])

    def test_description_is_cut_to_160(self):
        seo = vehicle_seo("generation", " ".join(["Длинное"] * 20), 5)
        self.assertLessEqual(len(seo["description"]), 160)

    def test_no_made_to_order(self):
        for kind in ("make", "model", "generation"):
            seo = vehicle_seo(kind, "AITO", 3, models=2)
            self.assertNotIn("под заказ", (seo["title"] + seo["description"]).lower())


class CategoryTests(SimpleTestCase):
    def test_long_parent_retains_product_type(self):
        parent = "Защитное стекло экранов мультимедиа, приборных панелей, климат-контроля"
        self.assertEqual(category_title([parent, "AUDI"]), "Защитное стекло экранов мультимедиа AUDI")

    def test_title_absorbs_repeats(self):
        self.assertEqual(category_title(["Готовые лекала", "Фары", "Toyota", "Toyota Camry"]),
                         "Готовые лекала Фары Toyota Camry")

    def test_title_drops_blank_and_child_repeating_parent_part(self):
        self.assertEqual(category_title(["Фары", " ", "Фары  Toyota", "Toyota"]), "Фары Toyota")

    def test_long_path_is_trimmed_from_head(self):
        names = ["Готовые лекала", "Стёкла для фар", "Chevrolet Tahoe", "Tahoe рестайлинг GMT900"]
        title = category_title(names)
        self.assertEqual(title, "Стёкла для фар Chevrolet Tahoe Tahoe рестайлинг GMT900")
        self.assertEqual(category_title(names, limit=40), "Chevrolet Tahoe Tahoe рестайлинг GMT900")

    def test_last_part_is_cut_by_words_if_too_long(self):
        long_part = " ".join(["слово"] * 14)  # 83 символа
        title = category_title(["Раздел", long_part])

        self.assertLessEqual(len(title), 60)
        self.assertEqual(title, " ".join(["слово"] * 10))

    def test_single_part_of_69_chars_is_cut_without_breaking_word(self):
        title = category_title([" ".join(["Тойота"] * 10)])

        self.assertEqual(title, " ".join(["Тойота"] * 8))

    def test_section_purpose_replaces_generic_root(self):
        names = ["Готовые лекала для оклейки", "Лекала для датчиков парковки", "AUDI"]
        self.assertEqual(category_title(names), "Лекала для датчиков парковки AUDI")
        self.assertEqual(category_heading(names), "Лекала для датчиков парковки AUDI")

    def test_model_keeps_section_purpose_and_make(self):
        names = ["Готовые лекала для оклейки", "Лекала для экранов мультимедиа, приборных панелей, климат-контроля ",
                 "BMW", "X5"]
        self.assertEqual(category_title(names), "Лекала для экранов мультимедиа BMW X5")
        self.assertEqual(category_heading(names), "Лекала для экранов мультимедиа BMW X5")

    def test_heading_of_section_is_its_full_name(self):
        section = "Лекала для экранов мультимедиа, приборных панелей, климат-контроля"
        names = ["Готовые лекала для оклейки", section]
        self.assertEqual(category_heading(names), section)
        self.assertEqual(category_heading(["Готовые лекала для оклейки", "Антигравийные защитные пленки"]),
                         "Антигравийные защитные пленки")
        self.assertLessEqual(len(category_title(names)), 60)

    def test_heading_is_never_cut(self):
        long_tail = " ".join(["Длинная"] * 10)
        heading = category_heading(["Лекала для фар", long_tail])
        self.assertEqual(heading, f"Лекала для фар {long_tail}")
        self.assertLessEqual(len(category_title(["Лекала для фар", long_tail])), 60)

    def test_make_names_are_not_a_section_purpose(self):
        for make in ("LADA (ВАЗ)", "Универсальные", "GREAT WALL", "2-series"):
            with self.subTest(make=make):
                self.assertEqual(category_heading(["Лекала для фар", make]), f"Лекала для фар {make}")

    def test_make_from_dictionary_is_vehicle_whatever_the_case(self):
        # Марка русскими словами со строчными («все модели») без справочника выглядела бы назначением.
        makes = frozenset(make_tokens(name) for name in ("Москвич", "Mercedes-Benz", "LADA"))
        glass = "Защитное стекло экранов мультимедиа, приборных панелей, климат-контроля"
        for make, expected in (
            ("Москвич (все модели)", "Защитное стекло экранов мультимедиа Москвич (все модели)"),
            ("MERCEDES BENZ", "Защитное стекло экранов мультимедиа MERCEDES BENZ"),
            ("LADA (ВАЗ)", "Защитное стекло экранов мультимедиа LADA (ВАЗ)"),
        ):
            with self.subTest(make=make):
                self.assertEqual(category_heading([glass, make], makes), expected)
                self.assertLessEqual(len(category_title([glass, make], makes=makes)), 60)
        self.assertEqual(category_heading([glass, "Москвич (все модели)"]), "Москвич (все модели)")

    def test_dictionary_does_not_swallow_purpose_or_models(self):
        makes = frozenset({make_tokens("BMW"), make_tokens("Лада")})
        names = ["Готовые лекала для оклейки", "Лекала для салона автомобиля", "BMW", "5-series", "G30 рестайлинг"]
        self.assertEqual(category_heading(names, makes), "Лекала для салона автомобиля BMW 5-series G30 рестайлинг")
        # Модель глубже назначения со строчным словом («рестайлинг») назначением не становится.
        self.assertEqual(category_heading(["Лекала для фар", "Лада", "Гранта рестайлинг"], makes),
                         "Лекала для фар Лада Гранта рестайлинг")
        self.assertEqual(make_tokens("Mercedes-Benz"), ("mercedes", "benz"))
        self.assertEqual(category_heading(["Лекала для фар", "Ладога"], makes), "Лекала для фар Ладога")

    def test_long_mixed_names_keep_purpose_in_title(self):
        makes = frozenset({make_tokens("Chevrolet")})
        names = ["Готовые лекала для оклейки", "Лекала для стоек лобового стекла", "Chevrolet",
                 "Tahoe (GMT900) рестайлинг 2010-2014 Подготовка"]
        heading = category_heading(names, makes)
        title = category_title(names, makes=makes)
        self.assertEqual(heading, "Лекала для стоек лобового стекла Chevrolet Tahoe (GMT900) рестайлинг 2010-2014 Подготовка")
        self.assertLessEqual(len(title), 60)
        self.assertTrue(title.endswith("Подготовка"))

    def test_seo_description(self):
        seo = category_seo(["Готовые лекала", "Фары", "Toyota"], 22)
        self.assertEqual(seo["title"], "Готовые лекала Фары Toyota")
        self.assertEqual(seo["description"], "Готовые лекала Фары Toyota: 22 позиции. В наличии, доставка по России.")
        self.assertNotIn("под заказ", seo["description"].lower())
