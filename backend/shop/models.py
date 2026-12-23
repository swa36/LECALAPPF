from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

from delivery.destination import COUNTRY_CHOICES, DOMESTIC

from .inn import validate_inn


PRICE_TYPES = ("retail_price", "wholesale_price", "wholesale_price_2", "wholesale_price_3")
PRICE_TYPE_CHOICES = tuple(zip(PRICE_TYPES, ("Розничный", "Оптовый", "Оптовый 2", "Оптовый 3"), strict=True))
MIN_CART_QUANTITY = 1
MAX_CART_QUANTITY = 99


class Customer(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="customer", verbose_name="Пользователь",
    )
    phone = models.CharField("Телефон", max_length=16, blank=True)
    type_price = models.CharField("Тип цены", max_length=20, choices=PRICE_TYPE_CHOICES, default="retail_price")
    inn = models.CharField(
        "ИНН", max_length=12, blank=True, null=True, validators=[validate_inn],
    )
    organization = models.CharField("Организация", max_length=255, blank=True, null=True)
    personal_data_consent_at = models.DateTimeField("Дата согласия на обработку персональных данных", blank=True, null=True)
    policy_revision = models.CharField("Редакция политики при согласии", max_length=64, blank=True)

    class Meta:
        verbose_name = "Покупатель"
        verbose_name_plural = "Покупатели"

    def __str__(self):
        return self.user.get_username()


class SocialAccount(models.Model):
    """Аккаунт внешнего сервиса, которым покупатель входит в кабинет."""

    class Provider(models.TextChoices):
        YANDEX = "yandex", "Яндекс ID"
        VK = "vk", "VK ID"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="social_accounts", verbose_name="Пользователь",
    )
    provider = models.CharField("Сервис", max_length=16, choices=Provider.choices)
    uid = models.CharField("Идентификатор в сервисе", max_length=64)
    created_at = models.DateTimeField("Привязан", auto_now_add=True)

    class Meta:
        verbose_name = "Вход через сервис"
        verbose_name_plural = "Вход через сервисы"
        constraints = [models.UniqueConstraint(fields=("provider", "uid"), name="shop_social_account_unique")]

    def __str__(self):
        return f"{self.get_provider_display()}: {self.uid}"


class Cart(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cart",
        null=True, blank=True, verbose_name="Покупатель",
    )
    token = models.UUIDField("Токен корзины", default=uuid4, unique=True, editable=False)
    updated_at = models.DateTimeField("Обновлена", auto_now=True)

    class Meta:
        verbose_name = "Корзина"
        verbose_name_plural = "Корзины"


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items", verbose_name="Корзина")
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, verbose_name="Товар")
    applicability = models.ForeignKey(
        "vehicles.Applicability", on_delete=models.CASCADE, null=True, blank=True, verbose_name="Применяемость",
    )
    quantity = models.PositiveSmallIntegerField(
        "Количество", default=MIN_CART_QUANTITY,
        validators=[MinValueValidator(MIN_CART_QUANTITY), MaxValueValidator(MAX_CART_QUANTITY)],
    )

    class Meta:
        verbose_name = "Позиция корзины"
        verbose_name_plural = "Позиции корзины"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__range=(MIN_CART_QUANTITY, MAX_CART_QUANTITY)),
                name="shop_cart_item_quantity_range",
            ),
            models.UniqueConstraint(fields=("cart", "product", "applicability"), name="shop_cart_item_unique"),
            models.UniqueConstraint(
                fields=("cart", "product"), condition=models.Q(applicability__isnull=True),
                name="shop_cart_item_unique_without_link",
            ),
        ]


class SiteOrder(models.Model):
    class DeliveryMethod(models.TextChoices):
        PICKUP = "pickup", "Самовывоз"
        COURIER = "courier", "Курьер"
        POINT = "point", "Пункт выдачи"

    class PaymentMethod(models.TextChoices):
        CARD = "card", "Карта онлайн"
        INVOICE = "invoice", "Счёт"

    class Status(models.TextChoices):
        NEW = "new", "Новый"
        PAID = "paid", "Оплачен"
        CANCELED = "canceled", "Отменён"

    # Номер зависит от первичного ключа и ставится в транзакции создания.
    number = models.CharField("Номер", max_length=23, unique=True, null=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="site_orders",
        null=True, blank=True, verbose_name="Покупатель",
    )
    guest_cart_token = models.UUIDField("Токен гостевой корзины", null=True, editable=False)
    email = models.EmailField("Электронная почта")
    first_name = models.CharField("Имя", max_length=150)
    last_name = models.CharField("Фамилия", max_length=150)
    phone = models.CharField("Телефон", max_length=16)
    inn = models.CharField("ИНН", max_length=12, null=True, blank=True)
    organization = models.CharField("Организация", max_length=255, null=True, blank=True)
    delivery_method = models.CharField("Способ получения", max_length=7, choices=DeliveryMethod.choices)
    country = models.CharField("Страна", max_length=2, choices=COUNTRY_CHOICES, default=DOMESTIC)
    city = models.CharField("Город", max_length=255, blank=True)
    city_guid = models.CharField(
        "ФИАС города", max_length=64, blank=True,
        help_text="Для Казахстана и Беларуси — идентификатор города в DaData.",
    )
    address = models.TextField("Адрес", blank=True)
    point_code = models.CharField("Код пункта выдачи", max_length=255, blank=True)
    point_address = models.TextField("Адрес пункта выдачи", blank=True)
    tariff_id = models.PositiveBigIntegerField("Идентификатор тарифа", null=True, blank=True)
    tariff_name = models.TextField("Тариф", blank=True)
    provider = models.TextField("Перевозчик", blank=True)
    delivery_price = models.DecimalField("Стоимость доставки", max_digits=24, decimal_places=2, null=True, blank=True)
    goods_total = models.DecimalField("Сумма товаров", max_digits=24, decimal_places=2)
    total = models.DecimalField("Итого", max_digits=24, decimal_places=2)
    payment_method = models.CharField("Способ оплаты", max_length=7, choices=PaymentMethod.choices)
    status = models.CharField("Статус", max_length=8, choices=Status.choices, default=Status.NEW)
    paid_at = models.DateTimeField("Дата оплаты", null=True, blank=True)
    payment_transaction_id = models.CharField(
        "Транзакция CloudPayments", max_length=64, unique=True, null=True, editable=False,
    )
    payment_token = models.UUIDField("Токен оплаты", default=uuid4, unique=True, editable=False)
    payment_link_issued_at = models.DateTimeField("Ссылка перевыпущена", null=True, editable=False)
    receipt_consent_at = models.DateTimeField("Дата согласия на чек", null=True, blank=True)
    personal_data_consent_at = models.DateTimeField("Дата согласия на обработку персональных данных")
    comment = models.TextField("Комментарий покупателя", blank=True)
    exchange_1c = models.BooleanField("Передан в 1С", default=False)
    idempotency_key = models.UUIDField("Ключ идемпотентности", unique=True, editable=False)
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)

    class Meta:
        verbose_name = "Заказ сайта"
        verbose_name_plural = "Заказы сайта"
        ordering = ("-created_at", "-pk")

    @property
    def provider_name(self):
        from delivery.models import provider_name

        return provider_name(self.provider)

    @property
    def city_label(self):
        """Город для писем и 1С; у заказа в Казахстан или Беларусь — вместе со страной."""
        if not self.city or self.country == DOMESTIC:
            return self.city
        return f"{self.get_country_display()}, {self.city}"

    @property
    def ready_for_1c(self):
        """Заказ уходит в 1С сразу, не дожидаясь оплаты (решение владельца 2026-12-23)."""
        return self.status != self.Status.CANCELED

    @property
    def payment_link_valid(self):
        issued = self.payment_link_issued_at or self.created_at
        return bool(issued and timezone.now() < issued + timedelta(days=settings.PAYMENT_LINK_DAYS))

    @property
    def payment_url(self):
        if self.payment_method == self.PaymentMethod.CARD and self.payment_link_valid:
            return f"{settings.SITE_URL.rstrip('/')}/pay/{self.payment_token}/"
        return ""

    @property
    def invoice_url(self):
        # Гостевая ссылка на PDF: менеджер отправляет её покупателю после перевыпуска.
        if self.payment_method == self.PaymentMethod.INVOICE and self.payment_link_valid:
            return f"{settings.SITE_URL.rstrip('/')}/api/v1/pay/{self.payment_token}/invoice/"
        return ""

    def __str__(self):
        return self.number or "Заказ сайта"


class SiteOrderItem(models.Model):
    order = models.ForeignKey(SiteOrder, on_delete=models.CASCADE, related_name="items", verbose_name="Заказ")
    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT, verbose_name="Товар")
    applicability = models.ForeignKey(
        "vehicles.Applicability", on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Применяемость",
    )
    name = models.TextField("Название товара")
    article = models.CharField("Артикул", max_length=255)
    price = models.DecimalField("Цена", max_digits=10, decimal_places=2)
    quantity = models.PositiveSmallIntegerField("Количество")
    line_total = models.DecimalField("Сумма позиции", max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = "Позиция заказа"
        verbose_name_plural = "Позиции заказа"
        ordering = ("pk",)

    def __str__(self):
        return self.name


class InvoiceSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    company_name = models.CharField("Получатель", max_length=255)
    inn = models.CharField(
        "ИНН", max_length=12, validators=[validate_inn],
    )
    kpp = models.CharField("КПП", max_length=9, blank=True, validators=[RegexValidator(r"\A[0-9]{9}\Z")])
    address = models.CharField("Адрес", max_length=500)
    bank_name = models.CharField("Банк получателя", max_length=255)
    bik = models.CharField("БИК", max_length=9, validators=[RegexValidator(r"\A[0-9]{9}\Z")])
    account = models.CharField("Расчётный счёт", max_length=20, validators=[RegexValidator(r"\A[0-9]{20}\Z")])
    corr_account = models.CharField(
        "Корреспондентский счёт", max_length=20, validators=[RegexValidator(r"\A[0-9]{20}\Z")],
    )
    invoice_valid_days = models.PositiveSmallIntegerField(
        "Срок действия счёта, дней", default=3, validators=[MinValueValidator(1)],
    )
    vat_rate = models.DecimalField(
        "Ставка НДС, %", max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)], help_text="Пустое поле означает «Без НДС».",
    )
    logo = models.ImageField("Логотип", upload_to="shop/invoice/", blank=True)
    signature = models.ImageField("Подпись и печать", upload_to="shop/invoice/", blank=True)

    class Meta:
        verbose_name = "Реквизиты для счёта"
        verbose_name_plural = "Реквизиты для счёта"
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name="shop_invoice_settings_singleton")]

    def __str__(self):
        return self.company_name


class Inquiry(models.Model):
    class Kind(models.TextChoices):
        WHOLESALE = "wholesale", "Оптовикам"
        FEEDBACK = "feedback", "Обратная связь"

    kind = models.CharField("Тип", max_length=20, choices=Kind.choices)
    name = models.CharField("Имя", max_length=150)
    phone = models.CharField("Телефон", max_length=32, blank=True)
    email = models.EmailField("E-mail", blank=True)
    company = models.CharField("Компания", max_length=255, blank=True)
    city = models.CharField("Город", max_length=150, blank=True)
    message = models.TextField("Сообщение", max_length=5000)
    created_at = models.DateTimeField("Получена", auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Заявка с сайта"
        verbose_name_plural = "Заявки с сайта"

    def __str__(self):
        return f"{self.get_kind_display()}: {self.name}"


class AllowedEmailDomain(models.Model):
    """Почтовый домен, с которым можно зарегистрироваться (406-ФЗ), — как в VDF.

    Без точки в domain хранится зона (ru, рф): разрешены все адреса в ней и в её поддоменах.
    С точкой — конкретный домен (yandex.com), совпадение точное.
    """

    domain = models.CharField(
        "Домен", max_length=255, unique=True,
        help_text="Зона без точки (ru, рф) или конкретный домен (yandex.com).",
    )
    is_idn = models.BooleanField("Кириллический (IDN)", default=False)
    punycode = models.CharField("Punycode-форма", max_length=255, blank=True)
    is_active = models.BooleanField("Активен", default=True)

    class Meta:
        verbose_name = "Разрешённый e-mail-домен"
        verbose_name_plural = "Разрешённые e-mail-домены"
        ordering = ["domain"]

    def __str__(self):
        return self.domain

    @staticmethod
    def to_punycode(domain):
        """ASCII/punycode-форма домена; при ошибке кодирования — исходная строка."""
        if not domain:
            return ""
        try:
            return domain.encode("idna").decode("ascii")
        except UnicodeError:
            return domain

    @property
    def match_type(self):
        return "Конкретный домен" if "." in self.domain else "Зона"

    def _normalize(self):
        self.domain = (self.domain or "").strip().lower().lstrip("@.").rstrip(".")
        self.punycode = self.to_punycode(self.domain)
        self.is_idn = self.punycode != self.domain

    def clean(self):
        # Нормализуем до validate_unique, иначе «RU» и «ru.» обходят проверку уникальности.
        self._normalize()
        super().clean()

    def save(self, *args, **kwargs):
        self._normalize()
        super().save(*args, **kwargs)
