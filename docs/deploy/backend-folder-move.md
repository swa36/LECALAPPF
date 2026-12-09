# Выкладка на прод после переезда Django в `backend/`

Коммит c24259f перенёс код Django из корня репозитория в `backend/`. `git pull` на сервере
перенесёт только файлы под git. Неотслеживаемые файлы останутся в корне, и без ручного переноса
Django не запустится: `lekala_ppf/.env` не найдётся, а фото пропадут, потому что `MEDIA_ROOT` смотрит в пустую `backend/media`.

Сервер: `/var/www/LECALAPPF`, venv было `.venv/bin/python`, станет `backend/.venv/bin/python`, юниты `gunicorn`, `celery`, `celerybeat`,
конфиг celery `/etc/systemd/celery.conf`.

## Перед выкладкой

- [ ] `cd /var/www/LECALAPPF && git status --short` — отдельным шагом. Если есть изменённые
      отслеживаемые файлы, остановиться и разобраться (stash/commit), не делать `reset --hard`.
- [ ] Записать, что сейчас в юнитах, чтобы было с чем сравнить и куда откатить:
      `systemctl cat gunicorn celery celerybeat > /root/units-before-backend-move.txt`
      и `cp /etc/systemd/celery.conf /root/celery.conf.before-backend-move`.
- [ ] Найти пути к коду в nginx: `grep -rn "LECALAPPF" /etc/nginx/`.

## Выкладка

- [ ] Остановить: `systemctl stop celerybeat celery gunicorn`.
- [ ] Обновить код (`git pull` / checkout нужной ветки). После этого в корне остаются только
      неотслеживаемые файлы старых путей.
- [ ] Перенести неотслеживаемое в `backend/` (каждый пункт — если существует):

      cd /var/www/LECALAPPF
      mv lekala_ppf/.env backend/lekala_ppf/.env
      for d in media logs json DATA feed_for_marketplace backup templates; do
        [ -e "$d" ] && mv "$d" backend/
      done
      for d in src/OzonData src/WBData; do [ -e "$d" ] && mv "$d" backend/src/; done
      [ -e celerybeat-schedule ] && mv celerybeat-schedule* backend/
      ls lekala_ppf src 2>/dev/null   # должно остаться пусто или только __pycache__

- [ ] Юниты gunicorn, celery и celerybeat: `WorkingDirectory=/var/www/LECALAPPF/backend`.
      Код пишет в `logs/`, `json/`, `DATA/`, `src/WBData` относительно рабочей папки.
      Python теперь из `/var/www/LECALAPPF/backend/.venv/bin/...` (gunicorn, celery, celerybeat — поправить `ExecStart`).
      Окружение создать до перезапуска: `cd /var/www/LECALAPPF/backend && uv sync --frozen`; старый `/var/www/LECALAPPF/.venv` удалить после проверки.
      Если в `celery.conf` есть `CELERYD_CHDIR` или пути к логам и pid — поправить так же.
- [ ] nginx: `alias`/`root` для `/static/` и `/media/` → `/var/www/LECALAPPF/backend/static/`
      и `/var/www/LECALAPPF/backend/media/`. Проверить `nginx -t`.
- [ ] `systemctl daemon-reload && systemctl start gunicorn celery celerybeat && systemctl reload nginx`.
- [ ] Видеоинструкции категорий для сайта: рядом с каждым `media/video/*.mov` положить `.mp4`
      (без пересжатия, только переупаковка; нужен `ffmpeg`, при отсутствии — `apt install ffmpeg`):
      `cd backend && .venv/bin/python manage.py prepare_category_videos`. Повторный запуск безопасен.
      Пока `.mp4` нет, сайт отдаёт исходный `.mov` — он играет не во всех браузерах.

## Проверка

- [ ] `cd backend && .venv/bin/python manage.py check` — без ошибок.
- [ ] `journalctl -u gunicorn -u celery -n 50 --no-pager` — нет ImproperlyConfigured и FileNotFoundError.
- [ ] Админка открывается, фото товаров в админке видны (`/media/...` отдаёт 200).
- [ ] Фиды: `/ali/ali_feed/`, `/avito/avito_feed/`, `/avito/avito_stock/` отдают XML (читаются из `backend/feed_for_marketplace`).
- [ ] Через 10–15 минут в `backend/logs/` появляются свежие записи celery-задач.

## Откат

Вернуть юниты и `celery.conf` из сохранённых копий, переместить файлы обратно из `backend/`
в корень, `git checkout` предыдущего коммита, `systemctl daemon-reload` и перезапуск.

## Зависимости

- [ ] Python-окружение ведёт **uv**: `pyproject.toml` и `uv.lock` лежат в `backend/`, окружение — `backend/.venv`.
      Установка: `cd backend && uv sync --frozen` (ставит ровно то, что в `uv.lock`).
  Новое с этой веткой: `djangorestframework`, `drf-spectacular`, `nh3` (очистка HTML инфостраниц),
  `reportlab` и `number-to-string` (счёт PDF). Если на проде uv нет — поставить его до выкладки.
  `backend/req.txt` держим в том же составе, но источник правды — `pyproject.toml` + `uv.lock`.

## nginx и HTTPS для нового сайта (вход, корзина, заказ)

Вход и корзина работают на Django-сессии с проверкой CSRF. Чтобы POST-запросы с https-страниц
не получали 403, nginx для `/api/` обязан передавать исходный хост и схему:

```nginx
proxy_set_header Host $host;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Forwarded-For $remote_addr;
```

- [ ] В `.env`: `CSRF_TRUSTED_ORIGINS=https://lekalappf.ru` и `DEBUG=False`
      (тогда cookie сессии и CSRF уходят только по HTTPS).
- [ ] Django доверяет `X-Forwarded-Proto` (`SECURE_PROXY_SSL_HEADER`), поэтому nginx должен
      **сам выставлять** этот заголовок, а не пропускать присланный клиентом.
- [ ] Лимиты запросов (вход, регистрация, сброс пароля, заявки, подсказки доставки) считаются по IP
      из `X-Forwarded-For` (`DRF_NUM_PROXIES=1`). nginx должен **перезаписывать** его на `$remote_addr`:
      если пропускать присланный клиентом, бот обходит лимиты, меняя заголовок. Если перед nginx
      есть ещё один прокси (CDN), используйте `$proxy_add_x_forwarded_for` и `DRF_NUM_PROXIES=2`.
- [ ] Проверка после выкладки: войти на сайте и добавить товар в корзину — без ошибки
      «Не удалось добавить товар».
