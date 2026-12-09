import base64
import shutil
import tempfile
import uuid

from django.core.files.base import ContentFile
from django.test import override_settings

from catalog.models import (Category, Images, NameAdditionalAttributes, Prices, Product, TypePrices,
                            ValueAdditionalAttributes)
from catalog.tests import ONE_PX_PNG

RETAIL = "e57af511-4c46-11ec-a9c8-f8cab8387a55"


class StubCatalogMixin:
    """База сайта с одним деревом категорий, видом цен, реквизитом и фото."""

    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.media_override = override_settings(MEDIA_ROOT=self.media, ONEC_STUB_ENABLED=True)
        self.media_override.enable()
        TypePrices.objects.create(uuid_1C=RETAIL, type_price="Розничная", suffix="retail_price")
        self.attribute = NameAdditionalAttributes.objects.create(uuid_1C=uuid.uuid4(), name_attribute="Марка")
        self.root = Category.objects.create(uuid_1C=uuid.uuid4(), name="Готовые лекала для оклейки")
        self.zone = Category.objects.create(uuid_1C=uuid.uuid4(), name="Лекала для фар/фонарей автомобиля",
                                           parent=self.root)
        self.brand = Category.objects.create(uuid_1C=uuid.uuid4(), name="BMW", parent=self.zone)

    def tearDown(self):
        self.media_override.disable()
        shutil.rmtree(self.media, ignore_errors=True)
        super().tearDown()

    def add_product(self, name, code, category=None, with_image=False):
        product = Product.objects.create(
            uuid_1C=uuid.uuid4(), article_1C=code, code_1C=code, data_version=f"v-{code}",
            name=name, description=f"Описание {code}", stock=3, category=category or self.brand,
        )
        Prices.objects.create(product=product, retail_price=1990)
        ValueAdditionalAttributes.objects.create(product=product, attribute_name=self.attribute, value_attribute="BMW")
        if with_image:
            image = Images(product=product, filename="main.jpg", main=True)
            image.image.save("main.jpg", ContentFile(base64.b64decode(ONE_PX_PNG)), save=True)
        return product
