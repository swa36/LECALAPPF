import base64
import shutil
from datetime import datetime
from pathlib import Path

import requests
from catalog.image_compress import compress_jpeg, source_hash
from catalog.models import Images, Product
from django.conf import settings
from django.core.files.base import ContentFile
from requests.adapters import HTTPAdapter
from requests.auth import HTTPBasicAuth
from urllib3.util.retry import Retry


class ExChange1C:
    BASE_URL = settings.BASE_URL_1C_HS.rstrip("/") + "/"

    def __init__(self):
        self.auth = HTTPBasicAuth(settings.LOGIN_1C, settings.PASSWORD_1C)

        retry_strategy = Retry(
            total=2,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session = requests.Session()
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.session.headers.update({"Accept-Encoding": "gzip"})

    def _make_request(self, method, endpoint, params=None, json_body=None):
        url = self.BASE_URL + endpoint.lstrip("/")
        request_kwargs = {
            "method": method,
            "url": url,
            "params": params,
            "auth": self.auth,
            "timeout": 10,
        }
        if json_body is not None:
            request_kwargs["json"] = json_body

        try:
            response = self.session.request(**request_kwargs)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as exc:
            print(f"Ошибка запроса к 1С: {url}\n{exc}")
            return {"value": []}

    def get_products(self, page=1, page_size=200):
        return self._make_request(
            "GET",
            "products",
            params={"page": page, "page_size": page_size},
        )

    def get_all_products(self, page_size=200):
        first_page = self.get_products(page=1, page_size=page_size)
        items = list(first_page.get("items", []))
        pages = int(first_page.get("pages") or 1)

        for page in range(2, pages + 1):
            data = self.get_products(page=page, page_size=page_size)
            items.extend(data.get("items", []))

        return items

    def get_category(self):
        return self._make_request("GET", "categories")

    def get_name_additional_attributes(self):
        return self._make_request("GET", "attributes")

    def get_type_price(self):
        return self._make_request("GET", "pricetypes")

    def get_zones(self):
        """Справочник «Зоны оклейки» (дополнение к ТЗ 1С)."""
        return self._make_request("GET", "zones")

    def get_orders_in_shipping(self):
        return self._make_request("GET", "orders-in-shipping")

    def get_applicability_images(self, product_uuid, applicability_uuid):
        """Фото связки «товар — поколение» (ТЗ 1С, раздел 7)."""
        payload = self._make_request(
            "GET", f"product-images/{product_uuid}",
            params={"applicability": str(applicability_uuid)},
        )
        return payload.get("images", [])

    def get_generation_images(self, generation_uuid):
        """Фото поколения автомобиля (ТЗ 1С, раздел 7)."""
        return self._make_request("GET", f"generation-images/{generation_uuid}").get("images", [])

    def get_img(self, id_item):
        try:
            product = Product.objects.get(uuid_1C=id_item)
        except Product.DoesNotExist:
            print(f"Продукт с id={id_item} не найден")
            return

        payload = self._make_request("GET", f"product-images/{id_item}")
        image_records = payload.get("images", [])
        if not image_records:
            print(f"Нет изображений в 1С для товара {product.name}")
            return

        today = datetime.now().strftime("%d%m%y_%H%M")
        pending_images = []
        sequence_number = 1

        for image_info in image_records:
            is_main = bool(image_info.get("is_main"))
            filename = f"main_{today}.jpg" if is_main else f"{sequence_number}_{today}.jpg"
            base64_data = image_info.get("data_base64")
            if not base64_data:
                print("Не удалось получить изображение, обновление отменено.")
                return

            try:
                image_bytes = base64.b64decode(base64_data)
            except Exception as exc:
                print(f"Ошибка декодирования base64: {exc}, обновление отменено.")
                return

            pending_images.append(
                {
                    "filename": filename,
                    "main": is_main,
                    "bytes": image_bytes,
                }
            )
            if not is_main:
                sequence_number += 1

        # Картинки перекачиваются при любой смене data_version товара (правка
        # описания, реквизитов). Если сами файлы не поменялись — не трогаем ни
        # сайт, ни WB: иначе каждая правка карточки в 1С перезаливала бы фото.
        new_signature = [(image["main"], source_hash(image["bytes"])) for image in pending_images]
        if self._current_signature(product) == new_signature:
            print(f"Изображения товара {product.name} не изменились")
            return

        product.images.all().delete()
        media_path = Path(settings.MEDIA_ROOT) / "img" / product.code_1C
        if media_path.exists() and media_path.is_dir():
            try:
                shutil.rmtree(media_path)
            except Exception as exc:
                print(f"Ошибка при удалении папки изображений: {exc}")

        for image in pending_images:
            try:
                data = compress_jpeg(image["bytes"])
            except Exception as exc:
                print(f"{product.name}: фото {image['filename']} не пережато ({exc}), сохранён оригинал")
                data = image["bytes"]
            img_obj = Images.objects.create(
                product=product,
                filename=image["filename"],
                main=image["main"],
                source_hash=source_hash(image["bytes"]),
            )
            img_obj.image.save(image["filename"], ContentFile(data), save=True)

        # if hasattr(product, "ozon"):
        #     from ozon.tasks import update_img_ozon as sent_img_ozon
        #
        #     sent_img_ozon.delay(id=product.id)
        if hasattr(product, "wb"):
            from wildberries.tasks import sent_img_video as sent_img_wb

            sent_img_wb.delay(id=product.id)

    @staticmethod
    def _current_signature(product):
        """Картинки товара на сайте как [(main, sha256 оригинала)] в порядке выгрузки из 1С.

        Файлы хранятся пережатыми, поэтому берётся сохранённый отпечаток
        оригинала; у старых строк без него — отпечаток самого файла (это ещё
        оригинал из 1С). None, если файл не читается — тогда фото менялись.
        """
        signature = []
        for img in product.images.order_by("id"):
            if img.source_hash:
                signature.append((img.main, img.source_hash))
                continue
            try:
                with img.image.open("rb") as file:
                    signature.append((img.main, source_hash(file.read())))
            except (OSError, ValueError):
                return None
        return signature
