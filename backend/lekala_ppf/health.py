"""Проверка живости для docker compose и deploy.sh.

Ходят напрямую в 127.0.0.1:8000, минуя nginx и его пароль. 200 — gunicorn
отвечает и доступны база и кеш. При недоступности любого из них возвращаем 503.
"""
from django.core.cache import cache
from django.db import connection
from redis.exceptions import RedisError
from django.db.utils import DatabaseError
from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def ready(request):
    try:
        connection.ensure_connection()
    except DatabaseError:
        return JsonResponse({'status': 'database unavailable'}, status=503)
    try:
        cache.get("lekala:readiness")
    except (RedisError, OSError):
        return JsonResponse({'status': 'cache unavailable'}, status=503)
    return JsonResponse({'status': 'ok'})
