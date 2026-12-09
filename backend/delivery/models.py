from django.db import models


CDEK_PROVIDER = "cdek"


class DeliveryProvider(models.Model):
    """Транспортная компания из ApiShip. Покупатель видит только включённые здесь службы."""

    name = models.CharField("Название", max_length=100)
    provider_key = models.CharField(
        "Служба ApiShip", max_length=30, unique=True,
        help_text="Выбирается из служб, подключённых в кабинете ApiShip.",
    )
    is_active = models.BooleanField("Активна", default=True)
    for_door = models.BooleanField("Курьером до двери", default=True)
    for_pvz = models.BooleanField("До пункта выдачи", default=True)
    for_retail = models.BooleanField("Доступна розничным", default=True)
    for_wholesale = models.BooleanField("Доступна оптовым", default=True)
    excluded_tariff_ids = models.JSONField(
        "Скрытые тарифы ApiShip", default=list, blank=True,
        help_text="Номера тарифов ApiShip, которые не показываются покупателю, например [140, 141].",
    )
    display_order = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        ordering = ("display_order", "name")
        verbose_name = "Транспортная компания"
        verbose_name_plural = "Транспортные компании"

    def __str__(self):
        return self.name


def buyer_providers(*, wholesale: bool):
    """Службы, которые видит покупатель: включённые в админке и разрешённые его типу цен."""
    return DeliveryProvider.objects.filter(is_active=True, **{"for_wholesale" if wholesale else "for_retail": True})


def provider_name(key: str) -> str:
    if not key:
        return ""
    return DeliveryProvider.objects.filter(provider_key=key).values_list("name", flat=True).first() or key


def allowed_providers(*, to_point: bool, wholesale: bool) -> dict[str, list[int]]:
    """Ключи служб, доступных покупателю для способа доставки, и скрытые у них тарифы."""
    providers = buyer_providers(wholesale=wholesale).filter(**{"for_pvz" if to_point else "for_door": True})
    return {key: [tariff for tariff in excluded if isinstance(tariff, int)] if isinstance(excluded, list) else []
            for key, excluded in providers.values_list("provider_key", "excluded_tariff_ids")}


class DeliverySettings(models.Model):
    """Склад отправки, посылка по умолчанию и самовывоз. Одна запись."""

    sender_city = models.CharField("Город отправки", max_length=100, default="Калуга")
    sender_city_guid = models.CharField(
        "ФИАС-код города отправки", max_length=36, default="b502ae45-897e-4b6f-9776-6ff49740b537",
        help_text="GUID города по ФИАС: ApiShip считает доставку от него.",
    )
    sender_address = models.CharField("Адрес склада", max_length=255, default="ул. Механизаторов, 40")
    sender_index = models.CharField("Индекс склада", max_length=6, default="248008")
    parcel_weight = models.PositiveIntegerField("Вес посылки, г", default=500)
    parcel_extra_weight = models.PositiveIntegerField("Добавка за каждую позицию сверх первой, г", default=100)
    parcel_length = models.PositiveIntegerField("Длина, см", default=60)
    parcel_width = models.PositiveIntegerField("Ширина, см", default=10)
    parcel_height = models.PositiveIntegerField("Высота, см", default=10)
    pickup_enabled = models.BooleanField("Самовывоз включён", default=True)
    pickup_address = models.CharField("Адрес самовывоза", max_length=255, default="248008, Калуга, ул. Механизаторов, 40")

    class Meta:
        verbose_name = "Настройки доставки"
        verbose_name_plural = "Настройки доставки"

    def __str__(self):
        return "Настройки доставки"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> "DeliverySettings":
        return cls.objects.get_or_create(pk=1)[0]

    def sender(self) -> dict:
        return {
            "countryCode": "RU", "city": self.sender_city, "cityGuid": self.sender_city_guid,
            "address": self.sender_address, "index": self.sender_index,
        }
