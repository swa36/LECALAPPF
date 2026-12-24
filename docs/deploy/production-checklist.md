# Чек-лист запуска lekalappf.ru

Единый список проверок перед открытием и после значимых изменений. Подробности команд — в
[docker.md](docker.md); `dc` = `docker compose -f /opt/lekala/deploy/docker-compose.yml`, всё из
`/opt/lekala` от root. Статус — на 20.12.2026 (сайт открыт 20.12.2026).

Обозначения: ✅ проверено, ⏳ открыто, 👤 делает владелец.

## 1. Настройки Django

| Проверка | Команда / где | Ожидается | Статус |
|---|---|---|---|
| Сводка настроек без секретов и сверка с работающим сервером | `dc exec backend python manage.py check_runtime` | код 0, «Работающий сервер использует эти настройки» | ✅ |
| `SECRET_KEY` | там же, строка «SECRET_KEY» (значение не печатается) | «надёжный» | ✅ |
| `DEBUG=False` | там же + 404 без «Using the URLconf» (проверяет сама команда) | False | ✅ |
| Secure cookie | там же: `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, флаг Secure у живой cookie | True | ✅ |
| `ALLOWED_HOSTS` | там же | lekalappf.ru, www.lekalappf.ru, lpff.ru + loopback | ✅ |
| `CSRF_TRUSTED_ORIGINS` | там же | https://lekalappf.ru, https://www.lekalappf.ru, https://lpff.ru | ✅ |
| `SITE_URL` | там же | https://lekalappf.ru | ✅ |
| Проверки Django для прода | `dc exec backend python manage.py check --deploy --fail-level WARNING` | «no issues (2 silenced)» — W004/W008, их закрывает nginx | ✅ |

После любой правки `/etc/lekala/backend.env`:
`dc up -d --no-deps --force-recreate backend celery celerybeat`, затем `check_runtime`.

## 2. Сервисы

| Проверка | Команда | Ожидается | Статус |
|---|---|---|---|
| Контейнеры | `dc ps` | backend, frontend, imgproxy — healthy; celery, celerybeat — Up | ✅ |
| Redis | `dc exec backend python -c "…redis.Redis.from_url(settings.CELERY_BROKER_URL).ping()"` | True | ✅ |
| Celery | `dc exec celery celery -A lekala_ppf inspect ping` | «1 node online» | ✅ |
| Миграции | `dc exec backend python manage.py migrate --check` | код 0 | ✅ |
| nginx | `nginx -t` | «test is successful» (deploy.sh проверяет сам и откатывает файл при ошибке) | ✅ |
| Наблюдение | `systemctl list-timers \| grep lekala`, `systemctl --failed` | watch каждые 5 мин, backup в 03:15, ошибок нет | ✅ |

## 3. Резервные копии

| Проверка | Команда | Ожидается | Статус |
|---|---|---|---|
| Ежедневный дамп | `ls -lt /var/backups/lekala-daily` | дамп за сегодня; юнит сам проверяет его `pg_restore --list` | ✅ |
| Фото статей | `ls -d /var/backups/lekala-daily/blog-*` | папка за сегодня (после первого фото в статье) | ⏳ после выкладки раздела и обновления юнита |
| Дамп перед выкладкой | `ls -lt /var/backups/lekala` | последние 10 дампов deploy.sh | ✅ |
| Восстановление в изолированную базу | ниже | без ошибок, данные совпадают с рабочей | ✅ 20.12 |
| Копия вне сервера (БД и `/opt/lekala-data/media`, ~9 ГБ) | — | есть | ⏳ нет: дампы и фото только на этом диске |

Восстановление свежего дампа (рабочую базу не трогает, временную удаляет даже при ошибке):

    d=$(ls -1t /var/backups/lekala-daily/*.dump | head -1); db=lekala_restore_check
    runuser -u postgres -- createdb "$db"
    trap "runuser -u postgres -- dropdb --if-exists $db; rm -f /tmp/rc.dump" EXIT
    cp "$d" /tmp/rc.dump && chown postgres /tmp/rc.dump
    runuser -u postgres -- pg_restore --no-owner --no-privileges --exit-on-error -d "$db" /tmp/rc.dump && echo RESTORE_OK
    q="select (select count(*) from catalog_product), (select count(*) from catalog_category),
       (select count(*) from vehicles_applicability), (select count(*) from shop_siteorder),
       (select count(*) from auth_user)"
    runuser -u postgres -- psql -At -d "$db" -c "$q"; runuser -u postgres -- psql -At -d lekalappf -c "$q"

20.12.2026: дамп 03:15 восстановлен, товары/разделы/применимости/пользователи совпали
(7 610 / 1 137 / 10 049 / 1). Миграций в дампе 79 из 85: шесть применены дневной выкладкой.

Повторять раз в месяц и после изменения схемы БД.

## 4. Вход в админку (2FA)

| Шаг | Команда | Статус |
|---|---|---|
| Выдать телефон каждому сотруднику (все — суперпользователи) | `dc run --rm backend python manage.py otp_enroll <логин>` | ⏳ 👤 нужен телефон владельца |
| Сохранить 10 резервных кодов отдельно от телефона | выдаёт та же команда | ⏳ 👤 |
| Проверить резервный код: войти им в отдельном браузере (второй шаг → «Резервные коды»), затем выпустить новые | `otp_enroll <логин> --codes-only` | ⏳ |
| Включить: `ADMIN_REQUIRE_OTP=True` в backend.env, пересоздать контейнеры, `check_runtime` | раздел 1 | ⏳ |
| Проверить вход с кодом в отдельном браузере; без кода админка не открывается | — | ⏳ |

Сейчас `ADMIN_REQUIRE_OTP=False`: админку закрывают секретный адрес (`ADMIN_URL_PATH`) и пароль Django; пароля nginx с 20.12.2026 нет. Ключ и QR
в админке скрыты (`OTP_ADMIN_HIDE_SENSITIVE_DATA=True`), выдаёт их только `otp_enroll`.

## 5. Оплата картой (CloudPayments)

| Проверка | Где | Ожидается | Статус |
|---|---|---|---|
| Тестовые платежи на время приёмки | `CLOUDPAYMENTS_ALLOW_TEST_MODE=True` в backend.env → пересоздать → `check_runtime` | True только на время приёмки | ✅ приёмка не понадобилась |
| Check и Pay в кабинете | `https://lekalappf.ru/api/v1/payments/cloudpayments/check/` и `…/pay/`, POST | заданы | ✅ 👤 20.12 |
| Тестовый режим выключен перед реальными оплатами | `check_runtime` | `CLOUDPAYMENTS_ALLOW_TEST_MODE False` | ✅ |
| Боевые ключи в backend.env | `check_runtime`: «ключи заданы»; `curl https://lekalappf.ru/api/v1/payments/cloudpayments/options/` — новый Public ID | ✅ 20.12 |
| Пробная оплата небольшой суммы | лог backend: Check и Pay без «неверной подписью», заказ «оплачен», письма ушли | ⏳ 👤 |

## 6. SEO после переезда

| Проверка | Команда | Ожидается | Статус |
|---|---|---|---|
| robots.txt | `curl https://lekalappf.ru/robots.txt` | закрыты служебные разделы, `Sitemap: https://lekalappf.ru/sitemap.xml` | ✅ |
| sitemap | `curl https://lekalappf.ru/sitemap.xml` | адреса только https://lekalappf.ru/ | ✅ |
| canonical | `curl -s https://lekalappf.ru/catalog/ \| grep canonical` | https://lekalappf.ru/… | ✅ |
| Зеркала | `curl -I` для www.lekalappf.ru, lpff.ru, http:// | 301 на https://lekalappf.ru/ тот же путь | ✅ |
| Полный аудит | `docs/deploy/seo-deploy.md`, раздел 6 | см. [audit-2026-12-20.md](../seo/audit-2026-12-20.md) | ✅ |
| Редиректы Битрикса | [bitrix-map-2026-12-20.md](../seo/bitrix-map-2026-12-20.md) | 7 871 из 7 873 на рабочие страницы, без цепочек | ✅ |
| Яндекс Вебмастер | lekalappf.ru: права (TXT `yandex-verification` в DNS сохранён), sitemap, «Страницы в поиске», ошибки 404 и 5xx — раз в неделю месяц после переезда | ⏳ 👤 |
| Google Search Console | права (TXT `google-site-verification` в DNS сохранён), отправить sitemap, отчёт «Индексирование страниц» | ⏳ 👤 |
| Яндекс Метрика | `NUXT_PUBLIC_YANDEX_METRIKA_ID` в `/etc/lekala/frontend.env`, затем `dc up -d --no-deps frontend` ([seo-metrika.md](seo-metrika.md)) | ⏳ 👤 номер счётчика не задан — посещения не считаются |

## 7. Безопасность

| Проверка | Команда | Ожидается | Статус |
|---|---|---|---|
| Заголовки | `curl -sI https://lekalappf.ru/` | HSTS, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, базовая CSP | ✅ |
| Страницы оплаты и сброса пароля | `curl -sI https://lekalappf.ru/password-reset/confirm/?uid=x&token=y` | `Cache-Control: private, no-store`, `Referrer-Policy: no-referrer` | ✅ |
| Личные данные не кешируются | корзина, кабинет, заказ, оплата, API заказов и корзины | `no-store` (тесты: test_cart, test_orders, test_payments, test_invoice) | ✅ |
| CSP с nonce в пробном режиме | `curl -sI https://lekalappf.ru/ \| grep -i report-only` | `script-src … 'nonce-…'` | ⏳ после выкладки |
| Отчёты CSP | `grep CSP /opt/lekala-data/logs/nuxt/nuxt.log` | нет нарушений с наших страниц | ⏳ 1–2 недели |
| Строгая CSP | см. [csp.md](csp.md) | — | ⏳ не включать до проверки |
| HSTS на год | `add_header Strict-Transport-Security "max-age=31536000"` в обоих HTTPS-блоках nginx | после 2 недель без проблем с HTTPS и продлением сертификата | ⏳ |
| Пароль nginx | сайт открыт 20.12.2026 по решению владельца; с 20.12.2026 пароля нет и у админки: она на секретном адресе `ADMIN_URL_PATH` | ✅ 👤 |

## 8. План отката

1. **Код.** `./deploy.sh --rollback <commit>`: дамп БД, сборка и запуск указанного коммита.
   Схему БД не откатывает. Прежний коммит — в выводе deploy.sh («Сейчас: …») и в `git log`.
   Вернуться на свежий код: `git switch master && ./deploy.sh`.
2. **Миграции.** Откат схемы — только вручную: `dc exec backend python manage.py migrate <app> <миграция>`,
   если миграция обратима. Иначе — восстановление дампа, снятого deploy.sh перед выкладкой.
3. **База целиком.** Остановить запись (`dc stop backend celery celerybeat`), восстановить
   дамп из `/var/backups/lekala` в новую базу (раздел 3), сверить данные, затем
   переименовать базы и запустить контейнеры. Заказы и оплаты после времени дампа
   сверить с кабинетом CloudPayments и 1С.
4. **Настройки.** Перед правкой `backend.env`/`frontend.env` — копия `cp -p file file.bak-<дата>`.
   Откат: вернуть копию и пересоздать контейнеры (раздел 1).
5. **nginx.** deploy.sh сам возвращает прежний файл, если `nginx -t` не прошёл. Ручная правка —
   с копией в `/root/nginx-lekala.bak-<дата>`.
6. **CSP.** Если строгий режим что-то сломал: `NUXT_CSP_MODE=report` в frontend.env,
   `dc up -d --no-deps frontend`. Пересборка не нужна.
7. **Домен.** DNS lekalappf.ru у Timeweb; при аварии сервера — восстановление на новом сервере
   из копии вне сервера (раздел 3, пока не настроена).
