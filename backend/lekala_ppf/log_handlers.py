"""
Кастомный RotatingFileHandler с архивацией в папку по дате.

При ротации в полночь содержимое `logs/backend/django.log`
копируется в `logs/backend/2025-01-14/django.log`, а текущий файл
обрезается. Текущий день всегда лежит в корне папки.

Безопасен для НЕСКОЛЬКИХ процессов, пишущих в один файл (celery prefork
autoscale, gunicorn workers). Проблема стандартного
TimedRotatingFileHandler в этом сценарии: процесс, сделавший ротацию,
переименовывает файл — остальные процессы держат старые дескрипторы и
продолжают писать в заархивированный файл; а «отставший» процесс при
своей ротации перетирает архив свежим файлом.

Решение — схема copytruncate (как у logrotate):
- вместо rename: копируем вчерашний файл в папку даты и обрезаем текущий.
  Путь и inode не меняются — дескрипторы всех процессов остаются
  валидными, записи в режиме append продолжают идти в текущий файл;
- ротирует только файл со «вчерашним» mtime (truncate обновляет mtime,
  поэтому остальные процессы ротацию пропускают) и никогда не
  перезаписывает существующий архив;
- на случай внешнего переименования (logrotate без copytruncate) перед
  каждой записью сверяется inode пути с inode открытого дескриптора.

Цена copytruncate: записи других процессов между копированием и
обрезкой (микросекунды в полночь) могут потеряться — стандартный
компромисс logrotate.
"""
import logging
import os
import re
import shutil
import time
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler


class StorefrontFormatter(logging.Formatter):
    """Маскируем URL в целой строке, включая текст исключений."""

    def format(self, record):
        message = super().format(record)
        message = re.sub(r"(?i)(/pay/)[^/?\s\"']+", r"\1hidden", message)
        return re.sub(r"(?i)([?&](?:token|uid)=)[^&\s\"']+", r"\1hidden", message)


class DatedRotatingFileHandler(TimedRotatingFileHandler):
    def __init__(self, filename, **kwargs):
        kwargs.setdefault('when', 'midnight')
        kwargs.setdefault('interval', 1)
        kwargs.setdefault('backupCount', 0)  # старые папки не удаляем автоматически
        kwargs.setdefault('encoding', 'utf-8')
        super().__init__(filename, **kwargs)

    def _reopen_if_renamed(self):
        """Если файл по пути переименован/удалён извне (logrotate) —
        закрыть старый дескриптор и открыть актуальный файл."""
        try:
            st = os.stat(self.baseFilename)
        except FileNotFoundError:
            st = None

        if self.stream is None:
            self.stream = self._open()
            return

        fst = os.fstat(self.stream.fileno())
        if st is None or (st.st_ino, st.st_dev) != (fst.st_ino, fst.st_dev):
            self.stream.close()
            self.stream = self._open()

    def emit(self, record):
        try:
            if self.shouldRollover(record):
                self.doRollover()
            self._reopen_if_renamed()
            logging.FileHandler.emit(self, record)
        except Exception:
            self.handleError(record)

    def doRollover(self):
        """Ротация copytruncate: без переименований и без гонок процессов."""
        if self.stream:
            self.stream.close()
            self.stream = None

        try:
            st = os.stat(self.baseFilename)
            file_date = datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d')
            today = datetime.now().strftime('%Y-%m-%d')
            if file_date != today and st.st_size > 0:
                log_dir = os.path.dirname(self.baseFilename)
                log_filename = os.path.basename(self.baseFilename)
                dated_dir = os.path.join(log_dir, file_date)
                os.makedirs(dated_dir, exist_ok=True)
                dest = os.path.join(dated_dir, log_filename)
                if not os.path.exists(dest):
                    shutil.copy2(self.baseFilename, dest)
                # Обрезаем текущий файл. Дескрипторы других процессов
                # (append) продолжают писать в него же; truncate обновляет
                # mtime — их собственная ротация корректно пропустится
                with open(self.baseFilename, 'r+b') as f:
                    f.truncate(0)
        except (FileNotFoundError, OSError):
            pass

        self.stream = self._open()

        # Пересчёт следующей ротации — как в базовом классе
        current_time = int(time.time())
        new_rollover_at = self.computeRollover(current_time)
        while new_rollover_at <= current_time:
            new_rollover_at += self.interval
        self.rolloverAt = new_rollover_at
