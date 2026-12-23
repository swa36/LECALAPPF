import json
from decimal import Decimal
from typing import Dict, List

import requests
from django.conf import settings
from requests.auth import HTTPBasicAuth


# POST /order создаёт и сразу проводит документ ЗаказКлиента, поэтому ждём
# заметно дольше, чем на чтении справочников.
ORDER_TIMEOUT_SECONDS = 60


def _site_order_comment(order):
    payment = order.get_payment_method_display()
    if order.payment_method == "card":
        # Повторно заказ в 1С не отправляется: об оплате после передачи менеджеру приходит письмо.
        payment += ", оплачен" if order.status == "paid" else ", не оплачен на момент передачи"

    destination = ", ".join(part for part in (order.city_label, order.point_address or order.address) if part)
    if order.point_code:
        destination += f" (ПВЗ {order.point_code})"
    delivery = ", ".join(part for part in (
        order.get_delivery_method_display(), order.tariff_name, destination,
        # Покупатель платит доставку перевозчику; в заказе — примерная стоимость для менеджера.
        f"≈ {order.delivery_price:.2f} ₽ при получении" if order.delivery_method != "pickup" else "",
    ) if part)
    lines = [f"Телефон: {order.phone}", f"E-mail: {order.email}"]
    if order.inn:
        lines.append(f"ИНН: {order.inn}")
    lines.extend((f"Оплата: {payment}", f"Доставка: {delivery}"))
    if order.comment:
        lines.append(f"Комментарий покупателя: {order.comment}")
    return "\n".join(lines)


class OrderMarketplaceTo1C:
    """Передача заказов маркетплейсов и сайта в 1С."""

    BASE_URL = settings.BASE_URL_1C_HS.rstrip("/") + "/"

    PLATFORM_MAPPING = {
        "orderali": {
            "name": "Aliexpress",
            "number_field": "number_ali",
            "name_template": lambda o: f"{getattr(o, 'name_shop', 'Aliexpress')} {o.name} {o.family}",
            "number_1C": lambda o: f"AL00-{o.number_ali}",
        },
        "orderavito": {
            "name": "Avito",
            "number_field": "number_avito",
            "name_template": lambda o: f"Avito {o.number_avito}",
            "number_1C": lambda o: f"AV00-{o.number_avito}",
        },
        "orderozon": {
            "name": "OZON",
            "number_field": "number_ozon",
            "name_template": lambda o: f"{getattr(o, 'name_shop', 'OZON')} {o.number_ozon}",
            "number_1C": lambda o: f"OZ00-{o.number_ozon}",
        },
        "orderwb": {
            "name": "Wildberries",
            "number_field": "number_WB",
            "name_template": lambda o: f"{getattr(o, 'name_shop', 'Wildberries')} {o.number_WB}",
            "number_1C": lambda o: f"WB00-{o.number_WB}",
        },
        "orderym": {
            "name": "YandexMarket",
            "number_field": "number_ym",
            "name_template": lambda o: f"{getattr(o, 'name_shop', 'YandexMarket')} {o.number_ym}",
            "number_1C": lambda o: f"YA00-{o.number_ym}",
        },
        "siteorder": {
            "name": "Сайт",
            "number_field": "number",
            "name_template": lambda o: "Сайт: " + (o.organization or f"{o.last_name} {o.first_name}"),
            "number_1C": lambda o: o.number,
            "comment": _site_order_comment,
            "total_field": "goods_total",
        },
    }

    def __init__(self, order):
        self.order = order
        self.platform_info = self._get_platform_info()
        self.auth = HTTPBasicAuth(settings.LOGIN_1C, settings.PASSWORD_1C)

    def _get_platform_info(self) -> Dict:
        model_name = self.order._meta.model_name.lower()
        return self.PLATFORM_MAPPING.get(
            model_name,
            {
                "name": "Unknown",
                "number_field": None,
                "name_template": lambda o: "Unknown",
            },
        )

    def _get_order_items(self) -> List:
        if hasattr(self.order, "items"):
            return list(self.order.items.all())
        return [self.order]

    def _generate_order_comment(self, order_items: List) -> str:
        comment_factory = self.platform_info.get("comment")
        if comment_factory:
            return comment_factory(self.order)
        if self.platform_info["name"] == "Avito":
            adv_names = [
                item.name_advertisement_item
                for item in order_items
                if getattr(item, "name_advertisement_item", None)
            ]
            return f"{self.platform_info['name']}\n" + "\n".join(adv_names)
        number = getattr(self.order, self.platform_info["number_field"], "")
        return f"{self.platform_info['name']}\n{number}"

    def _number_value(self, value):
        if isinstance(value, Decimal):
            if value == value.to_integral_value():
                return int(value)
            return float(value)
        return value

    def _order_total(self):
        return getattr(self.order, self.platform_info.get("total_field", "price"))

    def _prepare_product_data(self, item) -> Dict:
        product = item.product
        quantity = getattr(item, "quantity", 1)
        price = getattr(item, "price", self._order_total())
        if self.platform_info["name"] == "Avito" and quantity:
            price = price / quantity
        if product is None:
            # Позиции заказа ссылаются на товар через GenericForeignKey, который
            # Django не защищает от удаления. Заказ уедет с пустой номенклатурой,
            # поэтому хотя бы говорим об этом вслух.
            print(
                f"Заказ {getattr(self.order, 'number_1C', '')}: позиция без товара "
                f"(object_id={getattr(item, 'object_id', '?')}) — "
                "в 1С уйдёт пустая номенклатура"
            )
        return {
            "Номенклатура_Key": str(product.uuid_1C)
            if product
            else "00000000-0000-0000-0000-000000000000",
            "Количество": int(quantity),
            "Цена": self._number_value(price),
        }

    def prepare_order_data(self) -> Dict:
        order_items = self._get_order_items()
        data = {
            "Покупатель": self.platform_info["name_template"](self.order),
            "Комментарий": self._generate_order_comment(order_items),
            "СуммаДокумента": self._number_value(self._order_total()),
            "Товары": [self._prepare_product_data(item) for item in order_items],
        }
        number_factory = self.platform_info.get("number_1C")
        if number_factory:
            data["Номер"] = number_factory(self.order)
        return data

    def send_to_1c(self, post: bool = False) -> bool:
        order_data = self.prepare_order_data()
        url = f"{self.BASE_URL}order"
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Accept-Encoding": "gzip",
        }
        body = json.dumps(order_data, ensure_ascii=False).encode("utf-8")

        try:
            # 1С создаёт и сразу проводит документ, это дольше обычного чтения.
            # На таймауте заказ помечен не будет и уедет повторно — а в 1С уже
            # может лежать созданный. Поэтому ждём долго.
            response = requests.post(
                url,
                auth=self.auth,
                data=body,
                headers=headers,
                timeout=ORDER_TIMEOUT_SECONDS,
            )
            try:
                response_data = response.json()
            except ValueError:
                response_data = {}

            if self._already_in_1c(order_data, response_data):
                # Заказ уже создан прошлой попыткой (например, ответ 1С не
                # дошёл по таймауту). Без отметки он слался бы каждые 5 минут.
                print(f"Заказ {order_data['Номер']} уже есть в 1С — отмечен переданным")
                return self._mark_exchanged()

            if response.status_code >= 400 or response_data.get("code"):
                print(f"Ошибка отправки заказа в 1С: {response.status_code} {response_data}")
                return False

            response.raise_for_status()
            if not response_data.get("ref_key"):
                print(f"1С не вернула ref_key заказа: {response_data}")
                return False

            return self._mark_exchanged()
        except requests.exceptions.RequestException as exc:
            print(f"Ошибка отправки заказа в 1С: {exc}")
            return False

    def _mark_exchanged(self) -> bool:
        self.order.exchange_1c = True
        self.order.save(update_fields=["exchange_1c"])
        return True

    @staticmethod
    def _already_in_1c(order_data: Dict, response_data: Dict) -> bool:
        """1С отказала, потому что документ с нашим номером уже существует."""
        number = order_data.get("Номер")
        error = str(response_data.get("error") or "")
        return bool(number) and f'"{number}"' in error and "не уникально" in error
