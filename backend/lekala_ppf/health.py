"""Проверка живости для docker compose и deploy.sh.

Ходят напрямую в 127.0.0.1:8000, минуя nginx и его пароль. 200 — gunicorn
отвечает и база доступна; 503 — процесс жив, но без базы работать не может.
"""
from django.db import connection
from django.db.utils import DatabaseError
from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def ready(request):
    try:
        connection.ensure_connection()
    except DatabaseError:
        return JsonResponse({'status': 'database unavailable'}, status=503)
    return JsonResponse({'status': 'ok'})
