"""Тестовый транспорт: запросы клиентов 1С уходят в заглушку через Django test Client."""
import json
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import urlencode

import requests
from django.test import Client

STUB_PREFIX = "/onec-stub/hs/prokopov/"


class _Response:
    def __init__(self, django_response):
        self.status_code = django_response.status_code
        self.ok = self.status_code < 400
        self.content = django_response.content
        self.text = self.content.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.content)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code}", response=self)


def _endpoint(url: str) -> str:
    from src.lekala_class.class_1C.ExChange1C import ExChange1C

    if url.startswith(ExChange1C.BASE_URL):
        return url[len(ExChange1C.BASE_URL):]
    return url.split("/hs/prokopov/", 1)[-1]


@contextmanager
def route_requests_to_stub():
    client = Client()

    def fake_request(session, method, url, **kwargs):
        path = STUB_PREFIX + _endpoint(url)
        if kwargs.get("params"):
            path += "?" + urlencode(kwargs["params"])
        extra = {}
        if kwargs.get("auth") is not None:
            prepared = requests.Request("GET", "http://stub/", auth=kwargs["auth"]).prepare()
            extra["HTTP_AUTHORIZATION"] = prepared.headers["Authorization"]
        if method.upper() == "GET":
            return _Response(client.get(path, **extra))
        data = kwargs.get("data") or b""
        if kwargs.get("json") is not None:
            data = json.dumps(kwargs["json"], ensure_ascii=False).encode("utf-8")
        content_type = (kwargs.get("headers") or {}).get("Content-Type", "application/json; charset=utf-8")
        return _Response(client.generic(method.upper(), path, data, content_type=content_type, **extra))

    with patch.object(requests.Session, "request", fake_request):
        yield
