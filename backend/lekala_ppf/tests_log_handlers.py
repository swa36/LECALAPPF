"""
Тесты DatedRotatingFileHandler: ротация в полночь при нескольких процессах.

Celery prefork (autoscale 10) и gunicorn (9 workers) держат по своему
экземпляру хендлера на один файл — два экземпляра в тестах имитируют
два процесса.
"""
import logging
import os
import tempfile
import time
from pathlib import Path

from django.test import TestCase

from lekala_ppf.log_handlers import DatedRotatingFileHandler, StorefrontFormatter


def _make_record(msg):
    return logging.LogRecord('test', logging.INFO, __file__, 1, msg, None, None)


class MultiprocessRotationTest(TestCase):
    def test_strip_payment_and_recovery_urls(self):
        record = _make_record('/api/v1/pay/private/payment-data/ /pay/private/ /confirm/?uid=user&token=secret')
        self.assertEqual(StorefrontFormatter().format(record),
                         '/api/v1/pay/hidden/payment-data/ /pay/hidden/ /confirm/?uid=hidden&token=hidden')

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = str(Path(self.dir.name) / 'celery_worker.log')
        self.handlers = []

    def tearDown(self):
        # Windows не удалит каталог, пока файлы открыты
        for h in self.handlers:
            h.close()
        self.dir.cleanup()

    def _handler(self):
        h = DatedRotatingFileHandler(self.path)
        h.setFormatter(logging.Formatter('%(message)s'))
        self.handlers.append(h)
        return h

    def _force_yesterday(self, *handlers):
        """Имитация перехода через полночь: файл «вчерашний», у хендлеров
        наступило время ротации."""
        yesterday = time.time() - 86400
        os.utime(self.path, (yesterday, yesterday))
        for h in handlers:
            h.rolloverAt = int(time.time()) - 10

    def _archived(self):
        dated_dirs = [p for p in Path(self.dir.name).iterdir() if p.is_dir()]
        if not dated_dirs:
            return None
        return dated_dirs[0] / 'celery_worker.log'

    def test_second_process_switches_to_new_file(self):
        """Процесс, не делавший ротацию сам, при первой же записи после
        полуночи пишет в НОВЫЙ файл, а не в заархивированный."""
        h1, h2 = self._handler(), self._handler()
        h1.emit(_make_record('до полуночи 1'))
        h2.emit(_make_record('до полуночи 2'))

        self._force_yesterday(h1, h2)
        h1.emit(_make_record('после полуночи A'))   # h1 ротирует
        h2.emit(_make_record('после полуночи B'))   # h2 должен переключиться

        current = Path(self.path).read_text(encoding='utf-8')
        self.assertIn('после полуночи A', current)
        self.assertIn('после полуночи B', current)

        archived = self._archived()
        self.assertIsNotNone(archived, 'архивная папка не создана')
        archived_text = archived.read_text(encoding='utf-8')
        self.assertIn('до полуночи 1', archived_text)
        self.assertNotIn('после полуночи', archived_text)




    def test_double_rollover_does_not_lose_archive(self):
        """Второй процесс, дозревший до ротации позже, не перетирает архив
        и не утаскивает в него свежий файл."""
        h1, h2 = self._handler(), self._handler()
        h1.emit(_make_record('вчерашняя запись'))

        self._force_yesterday(h1, h2)
        h1.emit(_make_record('свежая A'))
        # h2 не писал в полночь; его rolloverAt тоже в прошлом — при первой
        # записи он попытается ротировать УЖЕ СЕГОДНЯШНИЙ файл
        h2.emit(_make_record('свежая B'))

        archived_text = self._archived().read_text(encoding='utf-8')
        self.assertIn('вчерашняя запись', archived_text)
        self.assertNotIn('свежая', archived_text)

        current = Path(self.path).read_text(encoding='utf-8')
        self.assertIn('свежая A', current)
        self.assertIn('свежая B', current)




    def test_normal_single_process_rotation(self):
        """Обычная ротация одним процессом работает как раньше."""
        h1 = self._handler()
        h1.emit(_make_record('старая'))
        self._force_yesterday(h1)
        h1.emit(_make_record('новая'))

        self.assertIn('старая', self._archived().read_text(encoding='utf-8'))
        self.assertIn('новая', Path(self.path).read_text(encoding='utf-8'))

