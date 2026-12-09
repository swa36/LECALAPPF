from io import BytesIO
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.core.files.base import ContentFile
from django.test import override_settings
from PIL import Image

from catalog.models import Category, Images, Prices, Product
from vehicles.models import Applicability, ApplicabilityImage, CarModel, Generation, GenerationImage, Make
from vehicles.slugs import unique_slug


class MediaMixin:
    def setUp(self):
        super().setUp()
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=directory))


def image_file(filename, image_format="PNG"):
    with BytesIO() as buffer:
        Image.new("RGB", (4, 4), "blue").save(buffer, format=image_format)
        return ContentFile(buffer.getvalue(), name=filename)


def category(name, parent=None, show=True):
    return Category.objects.create(uuid_1C=uuid4(), name=name, parent=parent, show_on_site=show)


def product(name, category=None, price=1000, archive=False, images=0):
    identifier = uuid4()
    item = Product.objects.create(
        uuid_1C=identifier, name=name, category=category, is_archive=archive,
        article_1C=str(identifier), code_1C=str(identifier),
    )
    if price is not None:
        Prices.objects.create(product=item, retail_price=price)
    for index in range(images):
        filename = f"{index + 1}.png"
        Images.objects.create(product=item, filename=filename, image=image_file(filename), main=index == 0)
    return item


def link(product, make="AITO", model="M5", generation="I", year_from=2023, year_to=2026,
         in_production=True, site_name=None, images=0, generation_images=0):
    make, _ = Make.objects.get_or_create(name=make, defaults={"slug": lambda: unique_slug(Make, make)})
    model, _ = CarModel.objects.get_or_create(
        make=make, name=model, defaults={"slug": lambda: unique_slug(CarModel, model, make=make)},
    )
    generation, _ = Generation.objects.get_or_create(
        car_model=model, name=generation, year_from=year_from, year_to=year_to,
        defaults={
            "uuid_1C": uuid4(), "in_production": in_production,
            "years": f"{year_from}-{'' if in_production else year_to}",
            "slug": lambda: unique_slug(Generation, generation, car_model=model),
        },
    )
    fitment = Applicability.objects.create(
        uuid_1C=uuid4(), product=product, generation=generation,
        site_name=site_name if site_name is not None else f"{product.name} {make.name} {model.name}",
    )
    for image_model, owner, count in (
        (ApplicabilityImage, {"applicability": fitment}, images),
        (GenerationImage, {"generation": generation}, generation_images),
    ):
        for index in range(count):
            image_model.objects.create(
                **owner, file_uuid=uuid4(), order=index + 1, is_main=index == 0,
                image=image_file(f"{index + 1}.webp", "WEBP"),
            )
    return fitment
