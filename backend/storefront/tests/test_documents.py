from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase
from rest_framework.test import APIClient

from catalog.models import CategoryDocument
from storefront.paths import link_path
from storefront.tests.factories import MediaMixin, category, link, product


class ProductDocumentsTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.root = category("Готовые лекала")
        self.leaf = category("Фары", parent=self.root)

    def attach(self, section, filename, content=b"%PDF-1.4", order=100, name=""):
        return CategoryDocument.objects.create(
            category=section, file=ContentFile(content, name=filename), order=order, name=name,
        )

    def documents(self, item):
        response = self.api.get(f"/api/v1/products/{item.slug}/")
        self.assertEqual(response.status_code, 200)
        return response.json()["documents"]

    def test_product_gets_documents_of_nearest_category_with_files(self):
        self.attach(self.root, "Общая.pdf")
        film = product("Плёнка на фары", category=self.leaf)

        self.assertEqual([doc["name"] for doc in self.documents(film)], ["Общая"])

    def test_own_files_win_over_parent(self):
        self.attach(self.root, "Общая.pdf")
        self.attach(self.leaf, "Раскладка.pdf", order=2)
        self.attach(self.leaf, "Инструкция.docx", order=1)
        film = product("Плёнка на фары", category=self.leaf)

        documents = self.documents(film)

        self.assertEqual([doc["name"] for doc in documents], ["Инструкция", "Раскладка"])
        self.assertEqual([doc["ext"] for doc in documents], ["docx", "pdf"])

    def test_missing_file_skipped(self):
        document = self.attach(self.leaf, "Пропал.pdf")
        default_storage.delete(document.file.name)
        film = product("Плёнка на фары", category=self.leaf)

        self.assertEqual(self.documents(film), [])

    def test_missing_file_falls_back_to_parent(self):
        self.attach(self.root, "Общая.pdf")
        document = self.attach(self.leaf, "Пропал.pdf")
        default_storage.delete(document.file.name)
        film = product("Плёнка на фары", category=self.leaf)

        self.assertEqual([doc["name"] for doc in self.documents(film)], ["Общая"])

    def test_product_without_category(self):
        self.attach(self.root, "Общая.pdf")
        self.assertEqual(self.documents(product("Без раздела")), [])

    def test_link_detail_has_documents(self):
        self.attach(self.leaf, "Инструкция.pdf")
        fitment = link(product("Плёнка на фары", category=self.leaf))

        response = self.api.get(f"/api/v1{link_path(fitment)}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([doc["name"] for doc in response.json()["documents"]], ["Инструкция"])

    def test_cyrillic_name(self):
        content = b"%PDF-1.4 instruction"
        self.attach(self.leaf, "Инструкция фары.pdf", content=content)
        film = product("Плёнка на фары", category=self.leaf)

        [document] = self.documents(film)

        self.assertEqual(document["name"], "Инструкция фары")
        self.assertEqual(document["ext"], "pdf")
        self.assertEqual(document["size"], len(content))
        self.assertTrue(document["url"].startswith("/media/category_docs/"))
        self.assertNotIn(" ", document["url"])
