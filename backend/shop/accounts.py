import re
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from pages.models import StaticPage

from .cart import merge_guest_cart
from .emails import send_account_email
from .models import PRICE_TYPE_CHOICES, Customer
from .pricing import price_field


EMAIL_ALREADY_REGISTERED = "Этот e-mail уже зарегистрирован, войдите или восстановите пароль"
INVALID_LOGIN = "Неверный e-mail или пароль"
INVALID_RESET_LINK = "Ссылка для сброса пароля недействительна или устарела."


def check_password_rules(password, user, field):
    try:
        validate_password(password, user=user)
    except DjangoValidationError as error:
        raise serializers.ValidationError({field: error.messages}) from error


class AccountEmailSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def validate_email(self, value):
        return User.normalize_username(value).lower()


class ProfileSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=40)
    inn = serializers.CharField(
        required=False, allow_blank=True, allow_null=True,
        max_length=12, validators=Customer._meta.get_field("inn").validators,
    )
    organization = serializers.CharField(
        required=False, allow_blank=True, allow_null=True, max_length=255,
    )

    def validate_phone(self, value):
        phone = re.sub(r"[\s().-]", "", value)
        if not re.fullmatch(r"\+[0-9]{7,15}", phone):
            raise serializers.ValidationError("Введите телефон в международном формате, например +79001234567.")
        return phone

    def validate_inn(self, value):
        return value or None

    def validate_organization(self, value):
        return value or None


class RegisterSerializer(ProfileSerializer, AccountEmailSerializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=4096)
    personal_data_consent = serializers.BooleanField(write_only=True)

    def validate_email(self, value):
        email = super().validate_email(value)
        if len(email) > 150:
            raise serializers.ValidationError("Укажите e-mail длиной не более 150 символов.")
        if User.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).exists():
            raise serializers.ValidationError(EMAIL_ALREADY_REGISTERED)
        return email

    def validate_personal_data_consent(self, value):
        if not value:
            raise serializers.ValidationError("Подтвердите согласие на обработку персональных данных.")
        return value

    def validate(self, attrs):
        user = User(
            username=attrs["email"], email=attrs["email"],
            first_name=attrs["first_name"], last_name=attrs["last_name"],
        )
        check_password_rules(attrs["password"], user, "password")
        return attrs

    def create(self, validated_data):
        email = validated_data["email"]
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=email, email=email, password=validated_data["password"],
                    first_name=validated_data["first_name"], last_name=validated_data["last_name"],
                )
                policy_updated_at = StaticPage.objects.filter(slug="policy", is_published=True).values_list(
                    "updated_at", flat=True,
                ).first()
                Customer.objects.create(
                    user=user, phone=validated_data["phone"],
                    inn=validated_data.get("inn"), organization=validated_data.get("organization"),
                    personal_data_consent_at=timezone.now(),
                    policy_revision=policy_updated_at.isoformat() if policy_updated_at else "",
                )
        except IntegrityError:
            if User.objects.filter(username=email).exists():
                raise serializers.ValidationError({"email": [EMAIL_ALREADY_REGISTERED]}) from None
            raise
        return user


class LoginSerializer(AccountEmailSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=4096)


class MeSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    phone = serializers.SerializerMethodField()
    inn = serializers.CharField(source="customer.inn", allow_null=True)
    organization = serializers.CharField(source="customer.organization", allow_null=True)
    price_type = serializers.SerializerMethodField()
    price_type_label = serializers.SerializerMethodField()

    def get_phone(self, user) -> str:
        return getattr(getattr(user, "customer", None), "phone", "")

    def get_price_type(self, user) -> str:
        return price_field(user)

    def get_price_type_label(self, user) -> str:
        return dict(PRICE_TYPE_CHOICES)[price_field(user)]


class NewPasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=4096)


class PasswordChangeSerializer(NewPasswordSerializer):
    old_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=4096)


class PasswordResetConfirmSerializer(NewPasswordSerializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)


class AccountErrorSerializer(serializers.Serializer):
    detail = serializers.CharField()


FIELD_ERRORS = OpenApiResponse(response=OpenApiTypes.OBJECT, description="Ошибки по полям запроса.")
LOGIN_REQUIRED = OpenApiResponse(response=AccountErrorSerializer, description="Требуется вход.")
TOO_MANY_REQUESTS = OpenApiResponse(response=AccountErrorSerializer, description="Превышен лимит попыток.")


class AccountRateThrottle(ScopedRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


@method_decorator(never_cache, name="dispatch")
@method_decorator(csrf_protect, name="dispatch")
class AccountView(APIView):
    def get_authenticate_header(self, request):
        return "Session"


class RegisterView(AccountView):
    # Каждая регистрация шлёт письмо на указанный адрес: без лимита бот рассылает спам с нашего SMTP.
    throttle_classes = [AccountRateThrottle]
    throttle_scope = "register"

    @extend_schema(request=RegisterSerializer, responses={201: MeSerializer, 400: FIELD_ERRORS})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            user = serializer.save()
            merge_guest_cart(request, user)
        login(request, user)
        send_account_email("welcome", user, {
            "site_url": settings.SITE_URL.rstrip("/"),
        })
        return Response(MeSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(AccountView):
    throttle_classes = [AccountRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        request=LoginSerializer,
        responses={200: MeSerializer, 400: AccountErrorSerializer, 429: TOO_MANY_REQUESTS},
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if serializer.is_valid():
            user = authenticate(
                request, username=serializer.validated_data["email"],
                password=serializer.validated_data["password"],
            )
            if user is not None:
                merge_guest_cart(request, user)
                login(request, user)
                return Response(MeSerializer(user).data)
        return Response({"detail": INVALID_LOGIN}, status=status.HTTP_400_BAD_REQUEST)


class LogoutView(AccountView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(AccountView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: MeSerializer, 401: LOGIN_REQUIRED})
    def get(self, request):
        return Response(MeSerializer(request.user).data)

    @extend_schema(request=ProfileSerializer, responses={200: MeSerializer, 400: FIELD_ERRORS, 401: LOGIN_REQUIRED})
    @transaction.atomic
    def patch(self, request):
        serializer = ProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        fields = dict(serializer.validated_data)
        user = request.user
        names = {field: fields.pop(field) for field in ("first_name", "last_name") if field in fields}
        if names:
            for name, value in names.items():
                setattr(user, name, value)
            user.save(update_fields=names.keys())
        if fields:
            customer, _ = Customer.objects.update_or_create(user=user, defaults=fields)
            user.customer = customer
        return Response(MeSerializer(user).data)


class PasswordChangeView(AccountView):
    throttle_classes = [AccountRateThrottle]
    throttle_scope = "password_change"

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=PasswordChangeSerializer, responses={204: None, 400: FIELD_ERRORS, 401: LOGIN_REQUIRED},
    )
    @transaction.atomic
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if not user.check_password(serializer.validated_data["old_password"]):
            raise serializers.ValidationError({"old_password": ["Неверный текущий пароль."]})
        password = serializer.validated_data["new_password"]
        check_password_rules(password, user, "new_password")
        user.set_password(password)
        user.save(update_fields=["password"])
        update_session_auth_hash(request, user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetView(AccountView):
    throttle_classes = [AccountRateThrottle]
    throttle_scope = "password_reset"

    @extend_schema(request=AccountEmailSerializer, responses={204: None, 429: TOO_MANY_REQUESTS})
    def post(self, request):
        serializer = AccountEmailSerializer(data=request.data)
        if serializer.is_valid():
            for user in PasswordResetForm().get_users(serializer.validated_data["email"]):
                query = urlencode({
                    "uid": urlsafe_base64_encode(str(user.pk).encode()),
                    "token": default_token_generator.make_token(user),
                })
                send_account_email("password_reset", user, {
                    "reset_url": f"{settings.SITE_URL.rstrip('/')}/password-reset/confirm/?{query}",
                })
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetConfirmView(AccountView):
    throttle_classes = [AccountRateThrottle]
    throttle_scope = "reset_confirm"

    @extend_schema(request=PasswordResetConfirmSerializer, responses={204: None, 400: FIELD_ERRORS})
    @transaction.atomic
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            user_id = int(urlsafe_base64_decode(data["uid"]))
            user = User.objects.select_for_update().get(pk=user_id, is_active=True)
        except (ValueError, User.DoesNotExist):
            raise serializers.ValidationError({"token": [INVALID_RESET_LINK]}) from None
        if not user.has_usable_password() or not default_token_generator.check_token(user, data["token"]):
            raise serializers.ValidationError({"token": [INVALID_RESET_LINK]})
        check_password_rules(data["new_password"], user, "new_password")
        user.set_password(data["new_password"])
        user.save(update_fields=["password"])
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(AccountView):
    @extend_schema(responses={204: None})
    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)
