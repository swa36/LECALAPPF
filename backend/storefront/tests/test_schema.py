from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient


class SchemaTests(TestCase):
    def test_schema_valid_without_warnings(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / "schema.yaml"
            call_command("spectacular", "--validate", "--fail-on-warn", "--file", str(target))
            self.assertTrue(target.is_file())

    @override_settings(DEBUG=False)
    def test_schema_closed_for_anonymous_on_prod(self):
        response = APIClient().get("/api/v1/schema/")
        self.assertEqual(response.status_code, 403)
