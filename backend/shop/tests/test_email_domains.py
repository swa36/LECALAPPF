from django.core.cache import cache
from django.test import TestCase, override_settings

from shop.email_domains import is_allowed_email_domain
from shop.models import AllowedEmailDomain


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class AllowedEmailDomainTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_default_list_allows_ru_rf_and_yandex_com(self):
        allowed = (
            "a@mail.ru", "a@YANDEX.RU", "a@sub.company.ru", "a@почта.рф", "a@xn--80a1acny.xn--p1ai",
            "a@yandex.com", "a@list.ru.",
        )
        denied = (
            "a@gmail.com", "a@mail.yandex.com", "a@ru.com", "a@evilru", "a@mail.kz", "a@tut.by",
            "", None, "no-at-sign", "a@",
        )
        for email in allowed:
            with self.subTest(email=email):
                self.assertTrue(is_allowed_email_domain(email))
        for email in denied:
            with self.subTest(email=email):
                self.assertFalse(is_allowed_email_domain(email))

    def test_changes_in_admin_apply_at_once(self):
        self.assertFalse(is_allowed_email_domain("a@mail.kz"))
        domain = AllowedEmailDomain.objects.create(domain=" KZ. ")
        self.assertEqual((domain.domain, domain.punycode, domain.is_idn), ("kz", "kz", False))
        self.assertTrue(is_allowed_email_domain("a@mail.kz"))
        AllowedEmailDomain.objects.filter(domain="ru").update(is_active=False)
        AllowedEmailDomain.objects.get(domain="рф").save()  # сохранение в админке сбрасывает кэш
        self.assertFalse(is_allowed_email_domain("a@mail.ru"))
        domain.delete()
        self.assertFalse(is_allowed_email_domain("a@mail.kz"))
