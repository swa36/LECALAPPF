from django.test import SimpleTestCase

from reviews.moderation import needs_check


class NeedsCheckTests(SimpleTestCase):
    def test_contacts_links_and_profanity_wait_for_check(self):
        for text in (
            "Звоните +7 (900) 123-45-67", "мой номер 89001234567", "тел 900-123-45-67", "+375 29 123 45 67", "пишите на test@example.com",
            "подробнее https://example.com/1", "купил на example.ru дешевле", "мой телеграм @some_user",
            "полная хуйня", "заебался клеить", "ну и бля",
        ):
            with self.subTest(text):
                self.assertTrue(needs_check("", text))

    def test_ordinary_reviews_are_published(self):
        for text in (
            "Подошло идеально на Kia Rio 2017-2022, клеил сам 2 часа.", "Стало не хуже, чем в студии за 15000 рублей",
            "Доставили быстро.Спасибо продавцу", "Плёнка для S90 2016-2025, размер верный",
            "Употреблять воду с мылом, учебное видео помогло", "Требует сноровки, себе взял ещё",
            "Застраховал машину, художник доволен", "На стекле 100% прозрачно, колебаний не было",
        ):
            with self.subTest(text):
                self.assertFalse(needs_check(text))
