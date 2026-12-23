"""Вход и регистрация через Яндекс ID и VK ID: правила магазина.

Привязанный аккаунт сервиса входит сразу. Для остальных профиль сервиса ждёт в сессии, а страница
витрины /login/social/ спрашивает согласие, пароль существующего кабинета или почту.
Кабинет находим только по подтверждённому: по id в сервисе или по паролю, никогда по почте из формы.
"""
import base64
import hashlib
import logging
import secrets
import time
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import authenticate, login
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponseRedirect
from django.urls import reverse
from django.utils.crypto import constant_time_compare, get_random_string
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound, Throttled
from rest_framework.response import Response

from .accounts import (
    FIELD_ERRORS,
    PHONE,
    TOO_MANY_REQUESTS,
    AccountEmailSerializer,
    AccountErrorSerializer,
    AccountRateThrottle,
    AccountView,
    MeSerializer,
    ProfileSerializer,
    create_customer_account,
    email_registered,
    login_username,
    return_path,
    send_welcome_email,
)
from .cart import merge_guest_cart
from .email_domains import EMAIL_ZONE_REGISTRATION_ERROR, is_allowed_email_domain
from .emails import send_shop_email
from .models import Customer, SocialAccount
from .oauth import OAuthError, OAuthUnavailable, enabled_providers


logger = logging.getLogger(__name__)

ATTEMPT = "social_attempt"
PENDING = "social_pending"
LIFETIME = 30 * 60
CODE_ATTEMPTS = 5

INVALID_PASSWORD = "Неверный пароль"
PASSWORD_ONLY = "В этот кабинет можно войти только по e-mail и паролю."
INVALID_CODE = "Неверный код. Проверьте последнее письмо."
CODE_EXPIRED = "Слишком много неверных попыток. Запросите новый код."
MAIL_FAILED = "Не удалось отправить письмо. Попробуйте ещё раз позже."


class AttemptExpired(NotFound):
    default_detail = "Время на вход истекло. Начните вход заново."


class StepChanged(APIException):
    """Шаг уже другой (например, почту успели зарегистрировать): витрина перечитывает pending/."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Данные изменились. Проверьте форму и продолжите."


def password_only(user):
    """Сотрудники входят только по паролю: админку нельзя открыть чужим аккаунтом Яндекса."""
    return user.is_staff or user.is_superuser


def service_forbidden(user):
    return password_only(user) or not user.is_active


def login_page(error, next_path=None):
    query = {"social_error": error, **({"next": next_path} if next_path else {})}
    return HttpResponseRedirect(f"/login/?{urlencode(query)}")


def callback_url(provider):
    path = reverse("storefront:shop:social-callback", args=[provider.id])
    return settings.SITE_URL.rstrip("/") + path


def get_provider(provider_id):
    provider = enabled_providers().get(provider_id)
    if provider is None:
        raise Http404
    return provider


def clean_email(value):
    email = value.strip().lower()
    try:
        validate_email(email)
    except DjangoValidationError:
        return ""
    return email if len(email) <= 150 else ""


def clean_phone(value):
    phone = "+" + "".join(char for char in value if char in "0123456789")
    return phone if PHONE.fullmatch(phone) else ""


def get_pending(request):
    pending = request.session.get(PENDING)
    if not pending or pending["expires"] < time.time() or pending["provider"] not in enabled_providers():
        raise AttemptExpired
    return pending


def pending_mode(pending):
    if not pending["email"]:
        return "email"
    if email_registered(pending["email"]):
        return "link"
    if not is_allowed_email_domain(pending["email"]):
        # 406-ФЗ ограничивает регистрацию: нужна почта .ru или .рф.
        return "email"
    return "register" if pending["email_verified"] else "code"


def fill_profile(user, pending):
    """Пустые имя, фамилию и телефон берём из сервиса; заполненное покупателем не трогаем."""
    names = [field for field in ("first_name", "last_name") if pending[field] and not getattr(user, field)]
    for field in names:
        setattr(user, field, pending[field])
    if names:
        user.save(update_fields=names)
    customer, _ = Customer.objects.get_or_create(user=user)
    if pending["phone"] and not customer.phone:
        customer.phone = pending["phone"]
        customer.save(update_fields=["phone"])
    user.customer = customer


def sign_in(request, user):
    request.session.pop(PENDING, None)
    merge_guest_cart(request, user)
    login(request, user)


class SocialProviderSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()


class SocialPendingSerializer(serializers.Serializer):
    provider = serializers.CharField()
    provider_name = serializers.CharField()
    mode = serializers.ChoiceField(
        choices=["register", "link", "email", "code"],
        help_text="Что спросить: данные и согласие, пароль кабинета с этой почтой, почту или ещё и код из письма.",
    )
    email = serializers.CharField(
        help_text="При mode=email непустая почта не подходит для регистрации (406-ФЗ), её нужно заменить.",
    )
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    phone = serializers.CharField()
    next = serializers.CharField(help_text="Куда вернуть покупателя после входа.")


class SocialCompleteSerializer(ProfileSerializer):
    inn = organization = None
    personal_data_consent = serializers.BooleanField()
    code = serializers.CharField(required=False, allow_blank=True, max_length=20, help_text="Код из письма (mode=code).")

    def validate_personal_data_consent(self, value):
        if not value:
            raise serializers.ValidationError("Подтвердите согласие на обработку персональных данных.")
        return value


class SocialLinkSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=4096)


class SocialEmailSerializer(AccountEmailSerializer):
    email = serializers.EmailField(max_length=150)


EXPIRED = OpenApiResponse(response=AccountErrorSerializer, description="Попытка входа истекла.")
CHANGED = OpenApiResponse(response=AccountErrorSerializer, description="Шаг изменился: перечитать pending/.")


def pending_response(pending):
    provider = enabled_providers()[pending["provider"]]
    return Response(SocialPendingSerializer({
        **pending, "provider_name": provider.name, "mode": pending_mode(pending),
    }).data)


class SocialProvidersView(AccountView):
    @extend_schema(responses={200: SocialProviderSerializer(many=True)})
    def get(self, request):
        return Response([{"id": provider.id, "name": provider.name} for provider in enabled_providers().values()])


@extend_schema(exclude=True)
class SocialStartView(AccountView):
    """Переход браузера, а не запрос витрины: ошибки тоже возвращают на страницу входа."""

    throttle_classes = [AccountRateThrottle]
    throttle_scope = "social_start"

    def handle_exception(self, exc):
        if isinstance(exc, Throttled):
            return login_page("busy")
        return super().handle_exception(exc)

    def get(self, request, provider):
        provider = get_provider(provider)
        next_path = return_path(request.query_params.get("next")) or "/account/"
        if request.user.is_authenticated:
            return HttpResponseRedirect(next_path)
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        request.session[ATTEMPT] = {
            "provider": provider.id, "state": state, "verifier": verifier, "next": next_path,
            "expires": time.time() + LIFETIME,
        }
        return HttpResponseRedirect(provider.authorize_url(callback_url(provider), state, challenge))


@extend_schema(exclude=True)
class SocialCallbackView(AccountView):
    def get(self, request, provider):
        provider = get_provider(provider)
        params = request.query_params
        attempt = request.session.pop(ATTEMPT, None)
        if (
            not attempt or attempt["provider"] != provider.id or attempt["expires"] < time.time()
            or not constant_time_compare(attempt["state"], params.get("state", ""))
        ):
            return login_page("failed")
        next_path = attempt["next"]
        if params.get("error") == "access_denied":
            return login_page("denied", next_path)
        try:
            if not params.get("code"):
                raise OAuthError("нет кода авторизации")
            profile = provider.fetch_profile(params, callback_url(provider), attempt["verifier"])
        except OAuthError as error:
            level = logging.ERROR if isinstance(error, OAuthUnavailable) else logging.WARNING
            logger.log(level, "Вход через %s не удался: %s", provider.name, error)
            return login_page("failed", next_path)

        account = SocialAccount.objects.select_related("user").filter(provider=provider.id, uid=profile.uid).first()
        if account is not None:
            if service_forbidden(account.user):
                return login_page("forbidden", next_path)
            sign_in(request, account.user)
            return HttpResponseRedirect(next_path)

        email = clean_email(profile.email)
        # Отказываем сразу, а не после верного пароля. Почту подтвердил сервис, посторонний ответа не увидит.
        owner = User.objects.filter(username__iexact=login_username(email)).first() if email else None
        if owner is not None and service_forbidden(owner):
            return login_page("forbidden", next_path)
        request.session[PENDING] = {
            "provider": provider.id, "uid": profile.uid, "email": email, "service_email": email,
            "email_verified": bool(email),
            "first_name": profile.first_name.strip()[:150], "last_name": profile.last_name.strip()[:150],
            "phone": clean_phone(profile.phone), "next": next_path, "expires": time.time() + LIFETIME,
        }
        return HttpResponseRedirect("/login/social/")


class SocialPendingView(AccountView):
    @extend_schema(responses={200: SocialPendingSerializer, 404: EXPIRED})
    def get(self, request):
        return pending_response(get_pending(request))


class SocialEmailView(AccountView):
    """Почта от покупателя (сервис её не вернул, она не подходит или нужна другая): подтверждаем кодом."""

    throttle_classes = [AccountRateThrottle]
    throttle_scope = "social_email"

    @extend_schema(
        request=SocialEmailSerializer,
        responses={200: SocialPendingSerializer, 400: FIELD_ERRORS, 404: EXPIRED, 429: TOO_MANY_REQUESTS},
    )
    def post(self, request):
        pending = get_pending(request)
        serializer = SocialEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        if not is_allowed_email_domain(email) and not email_registered(email):
            raise serializers.ValidationError({"email": [EMAIL_ZONE_REGISTRATION_ERROR]})
        pending = {
            **pending, "email": email, "email_verified": email == pending["service_email"],
            "code": get_random_string(6, "0123456789"), "code_errors": 0,
        }
        # Зарегистрированной почте письмо не нужно: владение кабинетом подтвердит пароль.
        if pending_mode(pending) == "code":
            try:
                send_shop_email("email_code", [email], {"first_name": pending["first_name"], "code": pending["code"]})
            except OSError:
                logger.warning("Не удалось отправить код подтверждения почты.")
                raise serializers.ValidationError({"email": [MAIL_FAILED]}) from None
        request.session[PENDING] = pending
        return pending_response(pending)


class SocialCompleteView(AccountView):
    throttle_classes = [AccountRateThrottle]
    throttle_scope = "social_complete"

    @extend_schema(
        request=SocialCompleteSerializer,
        responses={201: MeSerializer, 400: FIELD_ERRORS, 404: EXPIRED, 409: CHANGED, 429: TOO_MANY_REQUESTS},
    )
    def post(self, request):
        pending = get_pending(request)
        mode = pending_mode(pending)
        if mode not in ("register", "code"):
            raise StepChanged
        serializer = SocialCompleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if mode == "code":
            self.check_code(request, pending, data.get("code", ""))
        try:
            with transaction.atomic():
                user = create_customer_account(
                    email=pending["email"], password=None, first_name=data["first_name"],
                    last_name=data["last_name"], phone=data["phone"],
                )
                SocialAccount.objects.create(user=user, provider=pending["provider"], uid=pending["uid"])
        except IntegrityError:
            raise StepChanged from None
        sign_in(request, user)
        send_welcome_email(user, provider_name=enabled_providers()[pending["provider"]].name)
        return Response(MeSerializer(user).data, status=status.HTTP_201_CREATED)

    def check_code(self, request, pending, code):
        if pending["code_errors"] >= CODE_ATTEMPTS:
            raise serializers.ValidationError({"code": [CODE_EXPIRED]})
        if not constant_time_compare(code.strip(), pending["code"]):
            request.session[PENDING] = {**pending, "code_errors": pending["code_errors"] + 1}
            raise serializers.ValidationError({"code": [INVALID_CODE]})


class SocialLinkView(AccountView):
    """Почта уже есть на сайте. Автоматически не привязываем: при обычной регистрации почта
    не подтверждается, и кабинет на чужой адрес мог завести кто угодно."""

    throttle_classes = [AccountRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        request=SocialLinkSerializer,
        responses={200: MeSerializer, 400: FIELD_ERRORS, 404: EXPIRED, 409: CHANGED, 429: TOO_MANY_REQUESTS},
    )
    def post(self, request):
        pending = get_pending(request)
        if pending_mode(pending) != "link":
            raise StepChanged
        serializer = SocialLinkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request, username=login_username(pending["email"]), password=serializer.validated_data["password"],
        )
        if user is None:
            raise serializers.ValidationError({"password": [INVALID_PASSWORD]})
        if password_only(user):
            raise serializers.ValidationError({"password": [PASSWORD_ONLY]})
        try:
            with transaction.atomic():
                SocialAccount.objects.create(user=user, provider=pending["provider"], uid=pending["uid"])
                fill_profile(user, pending)
        except IntegrityError:
            raise StepChanged from None
        sign_in(request, user)
        return Response(MeSerializer(user).data)
