# Выкладка SEO нового сайта: что сделать на сервере

Для разработчика. Владельцу — `seo-metrika.md` (Метрика и Вебмастер). Пути — как в `backend-folder-move.md`
(`/var/www/LECALAPPF/backend`).

## 1. Миграции

    cd /var/www/LECALAPPF/backend && uv sync --frozen && .venv/bin/python manage.py migrate

`vehicles.0002` добавляет `updated_at` поколениям и связкам и ставит всем строкам время миграции. Поэтому первое время
`<lastmod>` у всех страниц машин в `sitemap.xml` — дата выкладки. Это ожидаемо: дальше дата меняется только
при реальных изменениях из 1С.

## 2. Папка превью `media/og/`

Превью для ссылок (JPEG 1200×630) Django делает при первом запросе страницы и кладёт в `backend/media/og/`.
Папку создаёт сам, но писать в `media/` должен пользователь, под которым работает gunicorn:

    systemctl show gunicorn -p User -p Group
    sudo -u <user> test -w /var/www/LECALAPPF/backend/media && echo ok
    # если не ok:
    install -d -o <user> -g <group> /var/www/LECALAPPF/backend/media/og

Если записать нельзя, страницы работают, но у всех превью — логотип. Ошибка видна только в логе:
логгер `storefront.og_image` пишет WARNING в stderr gunicorn:

    journalctl -u gunicorn --since today | grep "Не удалось сделать превью"

Отдельной настройки nginx не нужно: `/media/` он уже отдаёт.

### Очистка старых превью (по желанию)

После смены фото старое превью остаётся в папке (30–150 КБ на страницу). Удалять безопасно: имя файла
вычисляется из фото, и превью создаётся заново при следующем запросе страницы. Строка для `crontab -e`
(раз в неделю, файлы старше 180 дней):

    0 4 * * 0 find /var/www/LECALAPPF/backend/media/og -type f -mtime +180 -delete

## 3. Переменные фронтенда

`NUXT_PUBLIC_SITE_URL=https://lekalappf.ru` — **обязательна**. Без неё `og:image` получается относительным
(`/media/og/…`), и ни Telegram, ни WhatsApp, ни ВК картинку не покажут, хотя страницы отвечают 200.
Проверка:

    curl -s http://127.0.0.1:3000/ | grep -o '<meta[^>]*og:image"[^>]*>'
    # content должен начинаться с https://lekalappf.ru/

`NUXT_PUBLIC_YANDEX_METRIKA_ID` и `NUXT_PUBLIC_YANDEX_VERIFICATION` вписываются как есть, без кавычек.
Пусто — ни счётчика, ни мета-тега.

Почему кавычки иногда нужны. Nuxt (Nitro) читает каждую `NUXT_*` через `destr`:
- строка вида `-?\d{1,16}(\.\d{1,17})?([eE][+-]?\d+)?` становится **числом**. Пример: `12345678` → 12345678,
  `123e45` → 1.23e+47, `12.50` → 12.5, а 16 цифр больше 9007199254740991 теряют точность.
  С ведущим нулём (`0123…`) строка остаётся строкой: `JSON.parse` её не принимает;
- короткие `true`, `false`, `null`, `undefined`, `NaN`, `Infinity` становятся этими значениями;
- значение, которое начинается с `"`, `[` или `{`, разбирается как JSON.

Номер счётчика в числе — не проблема: `ym()` принимает число. Код Вебмастера обычно из цифр и латинских букв,
такой код остаётся строкой. Если код подходит под правило «число» выше, его надо передать в JSON-кавычках,
чтобы `destr` вернул строку. Кавычки должны дойти до процесса, поэтому в юните systemd всё присвоение
берётся в одинарные кавычки:

    Environment='NUXT_PUBLIC_YANDEX_VERIFICATION="1234567890123456"'

(`Environment="NUXT_PUBLIC_YANDEX_VERIFICATION=1234567890123456"` не поможет: systemd снимет кавычки.)
После `systemctl daemon-reload` и перезапуска сравнить с кодом из Вебмастера:

    curl -s http://127.0.0.1:3000/ | grep -o 'yandex-verification[^>]*'

## 4. Адреса без слеша

Страница без слеша на конце (`/cart`, `/catalog?page=2`) отдаёт 301 на адрес со слешем, запрос сохраняется.
Это делает Nuxt (`frontend/server/middleware/trailingSlash.ts`), правило в nginx не нужно. `/api/`, `/media/`,
`/_nuxt/`, файлы (`/robots.txt`, `/sitemap.xml`, `/favicon.ico`…) не трогаются. Проверка:

    curl -sI https://lekalappf.ru/cart | grep -i -e '^HTTP' -e '^location'   # 301, location: /cart/

## 5. Проверка после выкладки

    cd /var/www/LECALAPPF/frontend
    NUXT_PUBLIC_SITE_URL=https://lekalappf.ru node tests/ssr-smoke.mjs http://127.0.0.1:3000

`NUXT_PUBLIC_SITE_URL` — тот же адрес, что у сервиса фронтенда: смоук сверяет с ним источник `og:image`.
Django смоук ищет на `http://127.0.0.1:8000` (иначе — `NUXT_API_INTERNAL_URL`). Вариант `--metrika` — только для
локальной сборки с `NUXT_PUBLIC_YANDEX_METRIKA_ID=<любой номер>` и `NUXT_PUBLIC_YANDEX_VERIFICATION=test-code`.

Затем вручную: ссылка на товар, на поколение и на главную в @WebpageBot (Telegram), в отладчике ВК и в WhatsApp.

## 6. Полный аудит витрины

Скрипт `backend/audit_seo.py` обходит все адреса из `sitemap.xml` и старые адреса Битрикса из
`json/bitrix-catalog.json` (товары и их разделы). Только GET, без переходов по редиректам, 2 потока
с паузой 0,25 с. Запускать с рабочей машины, не с сервера:

    cd backend
    SEO_USER=… SEO_PASSWORD=… uv run python audit_seo.py

Отчёт дописывается в `backend/logs/seo.jsonl` (`SEO_REPORT` меняет путь). Сбои 429/502/503/504 и сети
повторяются с паузами 5, 15 и 45 с. Если сервер не поднялся, обход останавливается, а повторный
запуск продолжает с того же места. В итоге: дубли title, description и H1, ошибки canonical и noindex,
расхождения Offer с видимой ценой, старые адреса без 301 и 301 на адреса, которые не отдают 200.
