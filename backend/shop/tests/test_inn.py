from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from shop.inn import INN_CHECKSUM_ERROR, INN_FORMAT_ERROR, inn_is_valid, validate_inn


class InnTests(SimpleTestCase):
    def test_accepts_organization_and_entrepreneur_inn(self):
        for inn in ("7707083893", "4028001234", "402916149469", "402800123479"):
            with self.subTest(inn=inn):
                self.assertTrue(inn_is_valid(inn))
                validate_inn(inn)

    def test_rejects_wrong_check_digit(self):
        for inn in ("7707083894", "4028001235", "402800123478", "402800123489", "1234567890", "123456789012"):
            with self.subTest(inn=inn):
                self.assertFalse(inn_is_valid(inn))
                with self.assertRaisesMessage(ValidationError, INN_CHECKSUM_ERROR):
                    validate_inn(inn)

    def test_rejects_wrong_format(self):
        for inn in ("", "402800123", "40280012345", "4028001234x", "１２３４５６７８９０", None):
            with self.subTest(inn=inn):
                self.assertFalse(inn_is_valid(inn))
                with self.assertRaisesMessage(ValidationError, INN_FORMAT_ERROR):
                    validate_inn(inn)
