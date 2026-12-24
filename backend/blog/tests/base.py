from io import BytesIO

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from blog import publishing
from blog.access import EDITORS_GROUP
from blog.images import store_image
from blog.models import Article
from catalog.models import Category, Product
from storefront.tests import factories

TEXT = {"id": "t", "type": "paragraph", "data": {"text": "Текст"}}


def photo_file(size=(20, 20), name="photo.jpg", kind="JPEG", mode="RGB", **save):
    buffer = BytesIO()
    Image.new(mode, size, "red" if mode == "RGB" else (255, 0, 0, 0)).save(buffer, kind, **save)
    return SimpleUploadedFile(name, buffer.getvalue())


def product_block(product):
    return {"id": f"p{product.pk}", "type": "product", "data": {"id": product.pk}}


class BlogTestCase(factories.MediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = User.objects.create_user("editor@example.ru", "editor@example.ru", "x")
        cls.editor.groups.add(Group.objects.get(name=EDITORS_GROUP))

    def make_article(self, **data):
        article = Article.objects.create()
        cover = store_image(article, photo_file())
        return publishing.save_draft(
            article.pk, {"title": "Статья", "cover": cover.pk, "blocks": [TEXT], **data}, 0, self.editor,
        )

    def publish(self, article=None, **data):
        article = article or self.make_article(**data)
        return publishing.publish(article.pk, article.revision, self.editor)


class CatalogCase(BlogTestCase):
    """Каталог как в 1С: вид лекал → марка → модель; часть товаров известна только по разделу."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.root = factories.category("Готовые лекала для оклейки")
        cls.salon = factories.category("Лекала для салона автомобиля", cls.root)
        cls.salon_bmw = factories.category("BMW ", cls.salon)
        cls.salon_x5 = factories.category("X5", cls.salon_bmw)
        cls.salon_lada = factories.category("LADA (ВАЗ)", cls.salon)
        cls.edge = factories.category("Лекала для кромки дверей", cls.root)
        cls.edge_bmw = factories.category("BMW", cls.edge)
        cls.edge_any = factories.category("Универсальные", cls.edge)
        cls.glass = factories.category("Защитное стекло экранов")
        cls.glass_bmw = factories.category("BMW", cls.glass)

        cls.linked = factories.product("Салон X5", cls.salon_x5, images=1)
        cls.generation = factories.link(cls.linked, "BMW", "X5", "G05", 2018).generation
        cls.other_generation = factories.link(cls.linked, "BMW", "X6", "G06", 2019).generation
        cls.brand_edge = factories.product("Кромка BMW", cls.edge_bmw, price=500)
        cls.any_edge = factories.product("Кромка для всех", cls.edge_any)
        cls.lada = factories.product("Салон Веста", cls.salon_lada)
        lada_link = factories.product("Салон Гранта", cls.salon_lada)
        cls.vaz = factories.link(lada_link, "ВАЗ (LADA)", "Granta", "I").generation.car_model.make
        cls.screen = factories.product("Стекло BMW", cls.glass_bmw)
        cls.archived = factories.product("Архивный", cls.salon_bmw, archive=True)
        cls.x5 = cls.generation.car_model
        cls.bmw = cls.x5.make
        # Вставка в дерево сдвигает lft и rght соседей только в базе.
        for item in vars(cls).copy().values():
            if isinstance(item, (Category, Product)):
                item.refresh_from_db()
