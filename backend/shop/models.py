from uuid import uuid4

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models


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
        "ИНН", max_length=12, blank=True, null=True,
        validators=[RegexValidator(r"\A[0-9]{10}(?:[0-9]{2})?\Z", "ИНН должен содержать 10 или 12 цифр.")],
    )
    organization = models.CharField("Организация", max_length=255, blank=True, null=True)
    personal_data_consent_at = models.DateTimeField("Дата согласия на обработку персональных данных", blank=True, null=True)
    policy_revision = models.CharField("Редакция политики при согласии", max_length=64, blank=True)

    class Meta:
        verbose_name = "Покупатель"
        verbose_name_plural = "Покупатели"

    def __str__(self):
        return self.user.get_username()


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
