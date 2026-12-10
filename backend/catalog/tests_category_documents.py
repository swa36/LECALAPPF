from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase

from catalog.models import MAX_CATEGORY_DOCUMENT_SIZE, CategoryDocument
from storefront.tests.factories import MediaMixin, category


class CategoryDocumentTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.section = category("Лекала для фар")

    def document(self, filename="Инструкция фары.pdf", content=b"%PDF-1.4", **fields):
        return CategoryDocument.objects.create(
            category=self.section, file=ContentFile(content, name=filename), **fields,
        )

    def test_title_falls_back_to_file_name(self):
        self.assertEqual(self.document(name="").title, "Инструкция фары")
        self.assertEqual(self.document(name="Раскладка").title, "Раскладка")

    def test_rejects_other_extensions(self):
        document = CategoryDocument(category=self.section, file=ContentFile(b"MZ", name="setup.exe"))
        with self.assertRaises(ValidationError) as error:
            document.full_clean()
        self.assertIn("file", error.exception.message_dict)

    def test_rejects_files_over_20_mb(self):
        too_big = CategoryDocument(
            category=self.section, file=ContentFile(b"0" * (MAX_CATEGORY_DOCUMENT_SIZE + 1), name="big.pdf"),
        )
        with self.assertRaises(ValidationError) as error:
            too_big.full_clean()
        self.assertIn("file", error.exception.message_dict)

        just_fits = CategoryDocument(
            category=self.section, file=ContentFile(b"0" * MAX_CATEGORY_DOCUMENT_SIZE, name="fits.pdf"),
        )
        just_fits.full_clean()

    def test_file_removed_with_record_and_on_replace(self):
        document = self.document()
        old_name = document.file.name
        self.assertTrue(default_storage.exists(old_name))

        document.file = ContentFile(b"%PDF-new", name="Новая.pdf")
        document.save()
        self.assertFalse(default_storage.exists(old_name))
        new_name = document.file.name
        self.assertTrue(default_storage.exists(new_name))

        document.delete()
        self.assertFalse(default_storage.exists(new_name))

    def test_saving_without_new_file_keeps_it(self):
        document = self.document()
        document.name = "Другое название"
        document.save()
        self.assertTrue(default_storage.exists(document.file.name))

    def test_upload_path(self):
        self.assertTrue(self.document().file.name.startswith(f"category_docs/{self.section.pk}/"))
