"""Почтовые домены для регистрации — как в VDF.

406-ФЗ (от 31.07.2023) запрещает регистрацию на российских сайтах через иностранные почтовые
сервисы, поэтому новый кабинет создаётся только с почтой из списка AllowedEmailDomain.
Ограничение только на регистрацию: в уже созданный кабинет входят с любой почтой, а гость
с иностранной почтой оформляет заказ без кабинета.
"""
from django.core.cache import cache


ALLOWED_DOMAINS_CACHE_KEY = "shop:allowed_email_domains"

EMAIL_ZONE_REGISTRATION_ERROR = (
    "Зарегистрироваться можно только с почтой в зонах .ru и .рф: Федеральный закон от 31.07.2023 "
    "№ 406-ФЗ запрещает регистрацию на российских сайтах через иностранные почтовые сервисы. "
    "Укажите почту в зоне .ru или .рф (например, Яндекс или Mail.ru)."
)


def get_allowed_domain_forms():
    """Список кортежей ((domain, punycode), is_zone) для активных доменов."""
    cached = cache.get(ALLOWED_DOMAINS_CACHE_KEY)
    if cached is None:
        from .models import AllowedEmailDomain

        cached = [
            ((domain.domain, domain.punycode), "." not in domain.domain)
            for domain in AllowedEmailDomain.objects.filter(is_active=True)
        ]
        cache.set(ALLOWED_DOMAINS_CACHE_KEY, cached, None)
    return cached


def invalidate_allowed_domains_cache(*args, **kwargs):
    cache.delete(ALLOWED_DOMAINS_CACHE_KEY)


def is_allowed_email_domain(email):
    """True, если с этой почтой можно зарегистрироваться.

    Зона — суффиксное совпадение, домен с точкой — точное. Регистр не важен, кириллица
    и punycode распознаются оба. Пустой или некорректный адрес — False.
    """
    if not email or "@" not in email:
        return False
    domain = email.rsplit("@", 1)[1].strip().lower().rstrip(".")
    if not domain:
        return False
    for forms, is_zone in get_allowed_domain_forms():
        for form in forms:
            if not form:
                continue
            if domain == form or (is_zone and domain.endswith("." + form)):
                return True
    return False
