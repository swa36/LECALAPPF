import uuid

from django.db import IntegrityError, transaction
from django.test import TestCase

from catalog.models import Category, Product, Zone
from vehicles.models import Applicability, CarModel, Generation, Make


def make_product(code="P1"):
    category = Category.objects.create(uuid_1C=uuid.uuid4(), name="Лекала для фар")
    return Product.objects.create(
        uuid_1C=uuid.uuid4(), article_1C=code, code_1C=code, data_version="1",
        name="Плёнка", description="", category=category,
    )


def make_generation(make_name="AITO", model_name="M5"):
    make = Make.objects.create(name=make_name, slug=make_name.lower())
    car_model = CarModel.objects.create(make=make, name=model_name, slug=model_name.lower())
    return Generation.objects.create(
        uuid_1C=uuid.uuid4(), car_model=car_model, name="I", year_from=2021,
        year_to=2026, in_production=True, years="2021-", slug="i",
    )


class ModelsTest(TestCase):
    def test_product_generation_pair_is_unique(self):
        product = make_product()
        generation = make_generation()
        Applicability.objects.create(uuid_1C=uuid.uuid4(), product=product, generation=generation, site_name="x")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Applicability.objects.create(uuid_1C=uuid.uuid4(), product=product, generation=generation, site_name="y")

    def test_car_model_slug_unique_within_make(self):
        aito = Make.objects.create(name="AITO", slug="aito")
        kia = Make.objects.create(name="Kia", slug="kia")
        CarModel.objects.create(make=aito, name="M5", slug="m5")
        CarModel.objects.create(make=kia, name="M5", slug="m5")
        with self.assertRaises(IntegrityError), transaction.atomic():
            CarModel.objects.create(make=aito, name="M5 другая", slug="m5")

    def test_product_has_zones_and_template(self):
        product = make_product()
        zone = Zone.objects.create(uuid_1C=uuid.uuid4(), name="Фары", slug="fary")
        product.zones.add(zone)
        product.refresh_from_db()
        self.assertEqual(list(product.zones.all()), [zone])
        self.assertEqual(product.site_name_template, "")
