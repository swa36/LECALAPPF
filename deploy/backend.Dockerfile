# Образ бэкенда: Python-окружение и код Django (как в jootoon).
#
# Код запечён в образ и принадлежит root: процесс (UID 10001) его не меняет,
# правка «на живую» на сервере невозможна — выкладка только через ./deploy.sh.
# Всё, что код пишет на диск, подключает docker-compose из /opt/lekala-data
# по прежним путям внутри /app: media/, static/, logs/, feed_for_marketplace/,
# json/, backup/ (последнее — /var/backups/lekala). Секреты — /etc/lekala/backend.env,
# подключается как lekala_ppf/.env (только чтение).
#
# Сборка (контекст — папка backend):
#   docker build -f deploy/backend.Dockerfile -t lekala-backend backend

FROM python:3.13-slim-bookworm AS build

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv

# psycopg2 (не -binary) собирается из исходников: нужен компилятор и заголовки libpq.
# deb.debian.org (CDN Fastly) с российских серверов бывает недоступен — зеркало Яндекса
# (так же в newVDF).
RUN sed -i 's|deb.debian.org|mirror.yandex.ru|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3.13

WORKDIR /src
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev


FROM python:3.13-slim-bookworm

RUN sed -i 's|deb.debian.org|mirror.yandex.ru|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    # ffmpeg — .mp4 для видеоинструкций категорий (catalog/videos.py).
    && apt-get install -y --no-install-recommends libpq5 tzdata ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

COPY --from=build /opt/venv /opt/venv

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Europe/Moscow

WORKDIR /app
COPY . .
# Точки подключения данных. Без тома (например, manage.py в разовом контейнере
# без volumes) запись туда не падает, а уходит во временный слой контейнера.
RUN python -m compileall -q -j 0 /app \
    && mkdir -p media static logs feed_for_marketplace json backup \
    && chown app:app media static logs feed_for_marketplace json backup

USER app
