import logging

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .emails import send_shop_email
from .models import Inquiry


logger = logging.getLogger(__name__)


class InquirySerializer(serializers.ModelSerializer):
    personal_data_consent = serializers.BooleanField(write_only=True)
    # Ловушка для ботов: поле скрыто от людей и должно прийти пустым.
    website = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=200)

    class Meta:
        model = Inquiry
        fields = ("kind", "name", "phone", "email", "company", "city", "message", "personal_data_consent", "website")
        extra_kwargs = {field: {"required": False} for field in ("phone", "email", "company", "city")}

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Укажите имя.")
        return value.strip()

    def validate_message(self, value):
        if not value.strip():
            raise serializers.ValidationError("Напишите сообщение.")
        return value.strip()

    def validate_personal_data_consent(self, value):
        if not value:
            raise serializers.ValidationError("Подтвердите согласие на обработку персональных данных.")
        return value

    def validate(self, attrs):
        if not attrs.get("phone", "").strip() and not attrs.get("email", "").strip():
            raise serializers.ValidationError({"phone": ["Укажите телефон или e-mail."]})
        return attrs


class InquiryRateThrottle(ScopedRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


def send_inquiry_email(inquiry):
    context = {
        "inquiry": inquiry,
        "admin_url": settings.SITE_URL.rstrip("/") + reverse("admin:shop_inquiry_change", args=[inquiry.pk]),
    }
    try:
        send_shop_email("inquiry_manager", settings.SHOP_MANAGER_EMAILS, context)
    except OSError:
        logger.warning("Не удалось отправить письмо о заявке %s.", inquiry.pk)


@method_decorator(never_cache, name="dispatch")
@method_decorator(csrf_protect, name="dispatch")
class InquiryView(APIView):
    authentication_classes = ()
    permission_classes = ()
    throttle_classes = [InquiryRateThrottle]
    throttle_scope = "inquiry"

    @extend_schema(request=InquirySerializer, responses={
        201: OpenApiResponse(description="Заявка принята."),
        400: OpenApiResponse(description="Ошибки по полям."),
        429: OpenApiResponse(description="Слишком много заявок."),
    })
    def post(self, request):
        serializer = InquirySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop("personal_data_consent")
        if data.pop("website", ""):
            return Response(status=status.HTTP_201_CREATED)
        inquiry = Inquiry.objects.create(**data)
        transaction.on_commit(lambda: send_inquiry_email(inquiry), robust=True)
        return Response(status=status.HTTP_201_CREATED)
