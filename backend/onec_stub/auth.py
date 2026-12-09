import base64
from functools import wraps

from django.conf import settings
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import csrf_exempt


def _credentials_ok(header: str) -> bool:
    if not header.startswith("Basic "):
        return False
    try:
        login, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
    except (ValueError, UnicodeDecodeError):
        return False
    return (login, password) == (settings.LOGIN_1C, settings.PASSWORD_1C)


def stub_endpoint(view):
    """404, если заглушка выключена; 401 без Basic-авторизации 1С."""

    @csrf_exempt
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not settings.ONEC_STUB_ENABLED:
            raise Http404
        if not _credentials_ok(request.headers.get("Authorization", "")):
            response = JsonResponse({"error": "Требуется авторизация", "code": "UNAUTHORIZED"}, status=401)
            response["WWW-Authenticate"] = 'Basic realm="1C"'
            return response
        return view(request, *args, **kwargs)

    return wrapper


def json_response(data, status=200):
    return JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})
