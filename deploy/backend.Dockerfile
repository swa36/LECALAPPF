# Образ с Python-окружением Django. Код в образ не кладётся: docker-compose
# монтирует backend/ с сервера в /app. Так все пути, куда пишет код (logs/, json/,
# DATA/, media/, feed_for_marketplace/, src/WBData…), остаются там же, где были
# без Docker, а обновление кода — это git pull и перезапуск контейнеров.
# Пересобирать образ нужно только при смене pyproject.toml / uv.lock.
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
    && rm -rf /var/lib/apt/lists/*

COPY --from=build /opt/venv /opt/venv

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Europe/Moscow

WORKDIR /app
