from unittest.mock import patch

from django.db.utils import OperationalError
from django.test import TestCase


class HealthReadyTests(TestCase):
    def test_ready_answers_ok_when_database_is_reachable(self):
        response = self.client.get('/api/v1/health/ready/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})

    @patch('lekala_ppf.health.connection')
    def test_ready_answers_503_when_database_is_down(self, connection):
        connection.ensure_connection.side_effect = OperationalError('down')

        response = self.client.get('/api/v1/health/ready/')

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'status': 'database unavailable'})
