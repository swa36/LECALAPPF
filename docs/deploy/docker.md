# Выкладка lpff.ru в Docker (новый сайт + интеграции)

Заменяет запуск через systemd из `backend-folder-move.md`: перенос неотслеживаемых файлов в `backend/`
делается так же, а вместо юнитов gunicorn/celery/celerybeat работают контейнеры из `deploy/docker-compose.yml`.

Что где:
- Postgres 16, Redis, nginx, certbot — на сервере, как были. База в контейнеры не переносится.
- Контейнеры (сеть хоста): `backend` (gunicorn, 127.0.0.1:8000), `celery` (очереди celery, catalog, images),
  `celerybeat` (один!), `frontend` (Nuxt, 127.0.0.1:3000).
- Код Django монтируется из `/var/www/LECALAPPF/backend`, образ бэкенда — только Python-окружение.
  Обновление кода: `git pull` + `docker compose restart`. Пересборка `backend` — только при смене `uv.lock`,
  `frontend` — при любой смене кода витрины.
- Весь сайт закрыт паролем nginx (`/etc/nginx/lpff.htpasswd`): витрина, API, админка, static.
  Без пароля только то, что забирают маркетплейсы: фиды `/avito/`, `/ali/` и `/media/` — на фото
  ссылаются фиды (~70 тыс. ссылок `http://lpff.ru/media/…`), их же по адресу скачивает WB.
  Уведомления CloudPayments тоже за паролем: пока сайт закрыт, оплата не работает.
- Логи (как в newVDF) — `/var/www/LECALAPPF/logs/`, у каждого сервиса своя папка:
  `backend/` (django.log, gunicorn_access.log, gunicorn_error.log), `celery/` (celery_worker.log,
  celery_beat.log, archived_1c.log, new_item.log), `nuxt/nuxt.log`, `nginx/` (access.log, error.log).
  Текущий день — в корне папки, прошлые — в подпапках `YYYY-MM-DD`, старше 30 дней удаляются.
  django.log и celery_*.log ротирует приложение (`lekala_ppf/log_handlers.py`), остальное —
  logrotate (`deploy/logrotate/lekala.conf`).

Короткая запись команды ниже: `dc` = `docker compose -f /var/www/LECALAPPF/deploy/docker-compose.yml`.

## Почему нельзя держать старую и новую версии параллельно

Миграции ветки добавляют обязательные поля (`Category.slug`, `show_on_site`, `Product.site_name_template`…).
Старый код о них не знает, и после `migrate` его импорт 1С падает на каждом новом товаре или категории.
Поэтому переключение целиком: systemd-юниты останавливаются и **отключаются** (`disable`), иначе после
перезагрузки поднимутся оба celerybeat и задачи маркетплейсов пойдут дважды.

## Подготовка (сайт работает)

- [ ] `cd /var/www/LECALAPPF && git status --short` — отдельным шагом; изменённые отслеживаемые файлы → стоп.
- [ ] Место на диске: на сборку нужно ≥ 6 ГБ свободно (пик сборки 3,5–5 ГБ). Иначе диск заполнится
      и упадут Postgres, Redis и celery.

      journalctl --vacuum-size=300M
      mkdir -p /etc/systemd/journald.conf.d
      printf '[Journal]\nSystemMaxUse=300M\n' > /etc/systemd/journald.conf.d/size.conf
      systemctl restart systemd-journald
      rm -rf /root/.vscode-server     # VS Code скачает заново при подключении
      rm -rf /root/.cache/pip && apt-get clean

- [ ] Docker из репозитория Ubuntu: `apt install -y docker.io docker-compose-v2 apache2-utils`.
      Сразу ограничить логи контейнеров (по умолчанию без лимита), затем `systemctl restart docker`:

      echo '{"log-driver":"json-file","log-opts":{"max-size":"20m","max-file":"3"}}' > /etc/docker/daemon.json

- [ ] Образы собрать заранее из отдельной копии ветки, чтобы не держать сайт выключенным во время сборки:

      git -C /var/www/LECALAPPF fetch origin
      git -C /var/www/LECALAPPF worktree add /root/lekala-build origin/feature/vehicles-from-1c
      docker compose -f /root/lekala-build/deploy/docker-compose.yml build backend frontend
      git -C /var/www/LECALAPPF worktree remove /root/lekala-build
      docker builder prune -f      # промежуточные слои сборки — гигабайты

      Образы `lekala-backend` и `lekala-frontend` остаются в Docker и используются при запуске.
- [ ] Сохранить для отката: `systemctl cat gunicorn celery celerybeat > /root/units-before-docker.txt`,
      `cp /etc/nginx/sites-available/lekala /root/nginx-lekala.before-docker`,
      `cp lekala_ppf/.env /root/env.before-docker`.

## Переключение (сайт и обмен не работают ~15 минут)

- [ ] Копия базы: `sudo -u postgres pg_dump -Fc lekalappf > /root/lekalappf-before-docker.dump` (и проверить размер).
- [ ] `systemctl stop celerybeat celery gunicorn && systemctl disable celerybeat celery gunicorn`.
- [ ] `git checkout feature/vehicles-from-1c && git pull` (или нужный коммит).
- [ ] Перенести неотслеживаемое в `backend/` — блок из `backend-folder-move.md`, раздел «Выкладка»,
      **кроме `logs`**: папка логов остаётся в корне. Только `mv` (одна ФС): на копию 22 ГБ media места нет.
- [ ] Логи: старые файлы — в `logs/before-docker/`, задачи с собственными файлами — в `logs/celery/`:

      cd /var/www/LECALAPPF/logs
      mkdir -p backend celery nuxt nginx before-docker
      mv archived_1c.log new_item.log celery/ 2>/dev/null
      mv *.log before-docker/ 2>/dev/null
      install -m 755 ../deploy/logrotate/lekala-logs-to-dated-dirs /usr/local/sbin/
      cp ../deploy/logrotate/lekala.conf /etc/logrotate.d/lekala && logrotate -d /etc/logrotate.d/lekala
- [ ] `backend/lekala_ppf/.env`: `SITE_URL=https://lpff.ru`,
      `CSRF_TRUSTED_ORIGINS=https://lpff.ru,https://www.lpff.ru`, `DEBUG=False`, новые ключи ветки
      (ApiShip, CloudPayments, DaData, Яндекс Карты, почта, `SHOP_MANAGER_EMAILS`).
- [ ] `deploy/frontend.env` (не в git): `NUXT_PUBLIC_SITE_URL=https://lpff.ru`. Метрику и Вебмастер не включать,
      пока сайт под паролем.
- [ ] `dc run --rm backend python manage.py migrate`
- [ ] `dc run --rm backend python manage.py collectstatic --noinput`
- [ ] `dc up -d` и `dc ps` — все четыре `running`.
- [ ] Пароль: `htpasswd -c /etc/nginx/lpff.htpasswd <логин>`; `chown root:www-data`, `chmod 640`.
- [ ] `cp deploy/nginx/lpff.ru.conf /etc/nginx/sites-available/lekala && nginx -t && systemctl reload nginx`.

## После переключения

- [ ] `dc run --rm backend python manage.py check`
- [ ] Без пароля `https://lpff.ru/`, `/admin/`, `/api/v1/…` — 401; с паролем — витрина и вход в админку.
- [ ] Фиды без пароля отдают XML: `/ali/ali_feed/`, `/avito/avito_feed/`, `/avito/avito_stock/`; `/media/…` — 200.
- [ ] `logs/celery/celery_worker.log` и `celery_beat.log` пополняются, beat один (`dc ps`);
      `logs/backend/gunicorn_access.log`, `logs/nuxt/nuxt.log`, `logs/nginx/access.log` пишутся.
- [ ] Остатки WB: дождаться штатного прогона или запустить задачу вручную, в логе нет пачек с 409.
- [ ] В tmux `LPPF`: `dc run --rm backend python manage.py sync_vehicles` (долго).
- [ ] Видео категорий: `dc run --rm backend python manage.py prepare_category_videos` (ffmpeg в образе).
      Дальше .mp4 готовится сам после загрузки или смены видео у категории в админке.

## Откат

Старый код с новой схемой базы не работает, поэтому откат — вместе с базой:

    dc down
    git checkout master            # и вернуть файлы из backend/ в корень (обратный перенос)
    sudo -u postgres pg_restore --clean --if-exists -d lekalappf /root/lekalappf-before-docker.dump
    cp /root/nginx-lekala.before-docker /etc/nginx/sites-available/lekala && nginx -t && systemctl reload nginx
    systemctl enable --now gunicorn celery celerybeat

Всё, что попало в базу после переключения, при этом теряется. Остатки и каталог вернёт следующий обмен с 1С,
а заказы маркетплейсов, полученные за это время, придётся сверить вручную. Поэтому решать об откате лучше
сразу, по проверкам из раздела выше.
