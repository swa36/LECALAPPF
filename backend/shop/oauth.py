"""Вход через внешние сервисы: адрес авторизации, обмен кода и профиль покупателя.

Правила магазина (согласие, привязка, корзина) — в shop.social. Токены сервиса не сохраняем:
они нужны один раз, чтобы прочитать профиль. Особенности ответов взяты из newVDF
(backend/authentication/oauth_views.py), где этот вход давно работает.
"""
import time
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

import requests
from django.conf import settings


TIMEOUT = 10


class OAuthError(Exception):
    """Сервис отказал во входе. Текст — для журнала, без кодов и токенов."""


class OAuthUnavailable(OAuthError):
    """Сервис не дал пригодного ответа и после повтора."""


@dataclass(frozen=True)
class Profile:
    uid: str
    email: str = ""
    first_name: str = ""
    last_name: str = ""
    phone: str = ""


def _json(send, *args, **kwargs):
    """Ответ сервиса; обрыв, 5xx и страницу вместо JSON повторяем один раз."""
    for attempt in range(2):
        if attempt:
            time.sleep(1)
        try:
            response = send(*args, timeout=TIMEOUT, allow_redirects=False, **kwargs)
        except requests.RequestException as error:
            problem = type(error).__name__
            continue
        if response.status_code >= 500:
            problem = f"HTTP {response.status_code}"
            continue
        try:
            data = response.json()
        except ValueError:
            problem = f"не JSON, HTTP {response.status_code}"
            continue
        if not isinstance(data, dict):
            raise OAuthError(f"неожиданный ответ, HTTP {response.status_code}")
        # VK сообщает об ошибке и с кодом 200.
        if not response.ok or data.get("error"):
            raise OAuthError(f"HTTP {response.status_code} {data.get('error') or ''}".strip())
        return data
    raise OAuthUnavailable(f"{urlsplit(args[0]).netloc}: {problem}")


class YandexID:
    """https://yandex.ru/dev/id/doc/ru/codes/code-url"""

    id = "yandex"
    name = "Яндекс ID"
    authorize_endpoint = "https://oauth.yandex.ru/authorize"
    token_endpoint = "https://oauth.yandex.ru/token"
    profile_endpoint = "https://login.yandex.ru/info"

    @property
    def configured(self):
        return bool(settings.YANDEX_ID_CLIENT_ID and settings.YANDEX_ID_CLIENT_SECRET)

    def authorize_url(self, redirect_uri, state, challenge):
        # Без scope Яндекс запрашивает все права, отмеченные в настройках приложения.
        return f"{self.authorize_endpoint}?" + urlencode({
            "response_type": "code", "client_id": settings.YANDEX_ID_CLIENT_ID, "redirect_uri": redirect_uri,
            "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        })

    def fetch_profile(self, params, redirect_uri, verifier):
        token = _json(requests.post, self.token_endpoint, data={
            "grant_type": "authorization_code", "code": params.get("code", ""), "redirect_uri": redirect_uri,
            "client_id": settings.YANDEX_ID_CLIENT_ID, "client_secret": settings.YANDEX_ID_CLIENT_SECRET,
            "code_verifier": verifier,
        }).get("access_token")
        if not token:
            raise OAuthError("нет access_token")
        data = _json(
            requests.get, self.profile_endpoint, params={"format": "json"},
            headers={"Authorization": f"OAuth {token}"},
        )
        if not data.get("id"):
            raise OAuthError("нет id пользователя")
        phone = data.get("default_phone")
        return Profile(
            uid=str(data["id"]),
            email=data.get("default_email") or "",
            first_name=data.get("first_name") or "",
            last_name=data.get("last_name") or "",
            phone=(phone.get("number") or "") if isinstance(phone, dict) else "",
        )


class VKID:
    """OAuth 2.1 с PKCE: защищённый ключ не нужен, зато обязателен device_id из адреса возврата.

    https://id.vk.ru/about/business/go/docs/ru/vkid/latest/vk-id/connection/api-description
    """

    id = "vk"
    name = "VK ID"
    authorize_endpoint = "https://id.vk.ru/authorize"
    token_endpoint = "https://id.vk.ru/oauth2/auth"
    profile_endpoint = "https://id.vk.ru/oauth2/user_info"

    @property
    def configured(self):
        return bool(settings.VK_ID_CLIENT_ID)

    def authorize_url(self, redirect_uri, state, challenge):
        return f"{self.authorize_endpoint}?" + urlencode({
            "response_type": "code", "client_id": settings.VK_ID_CLIENT_ID, "redirect_uri": redirect_uri,
            "state": state, "scope": "email phone", "code_challenge": challenge, "code_challenge_method": "S256",
        })

    def fetch_profile(self, params, redirect_uri, verifier):
        token = _json(requests.post, self.token_endpoint, data={
            "grant_type": "authorization_code", "code": params.get("code", ""), "redirect_uri": redirect_uri,
            "client_id": settings.VK_ID_CLIENT_ID, "code_verifier": verifier,
            "device_id": params.get("device_id", ""), "state": params.get("state", ""),
        })
        if not token.get("access_token") or not token.get("user_id"):
            raise OAuthError("нет access_token или user_id")
        try:
            user = _json(requests.post, self.profile_endpoint, data={
                "client_id": settings.VK_ID_CLIENT_ID, "access_token": token["access_token"],
            }).get("user") or {}
        except OAuthError:
            # Покупатель уже подтверждён: имя и почту он укажет сам.
            user = {}
        email = user.get("email") or ""
        return Profile(
            uid=str(token["user_id"]),
            # id42@vk.com — служебный адрес, письма на него не доходят.
            email="" if email.lower().endswith("@vk.com") else email,
            first_name=user.get("first_name") or "",
            last_name=user.get("last_name") or "",
            # Номер из адреса возврата присылает браузер: годится только как подсказка в форме.
            phone=str(user.get("phone") or params.get("phone") or ""),
        )


PROVIDERS = {provider.id: provider for provider in (YandexID(), VKID())}


def enabled_providers():
    return {key: provider for key, provider in PROVIDERS.items() if provider.configured}
