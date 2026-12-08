"""Фото связок «товар — поколение» и поколений из 1С (ТЗ 1С, разделы 6 и 7)."""
import base64
import io
from typing import Callable

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image


def to_webp(raw: bytes, max_side: int = 1600, quality: int = 82) -> bytes:
    image = Image.open(io.BytesIO(raw))
    image = image.convert("RGBA" if image.mode in ("RGBA", "LA", "P") else "RGB")
    image.thumbnail((max_side, max_side))
    out = io.BytesIO()
    image.save(out, format="WEBP", quality=quality)
    return out.getvalue()


def _file_id(record: dict) -> str:
    return str(record.get("id") or record.get("file_uuid"))


def _signature(records) -> set[tuple[str, str]]:
    return {(_file_id(r), str(r.get("version") or "")) for r in records}


def _stored_signature(owner) -> set[tuple[str, str]]:
    return {(str(img.file_uuid), img.version) for img in owner.images.all()}


def _fk_name(owner) -> str:
    return owner.images.field.name


def sync_owner_images(owner, descriptors: list[dict], fetch: Callable[[], list[dict]]) -> bool:
    """Приводит фото владельца (Applicability или Generation) к описанию из `products`.

    Файлы качаются, только если изменился набор (id, version); иначе лишь
    обновляются порядок и признак главного. Возвращает True, если файлы менялись.
    """
    if _signature(descriptors) == _stored_signature(owner):
        by_id = {_file_id(d): d for d in descriptors}
        for img in owner.images.all():
            record = by_id[str(img.file_uuid)]
            values = {"order": int(record.get("order") or 1), "is_main": bool(record.get("is_main"))}
            if (img.order, img.is_main) != (values["order"], values["is_main"]):
                type(img).objects.filter(pk=img.pk).update(**values)
        return False

    records = fetch() if descriptors else []
    if descriptors and not records:
        print(f"{owner}: 1С не отдала фото, хотя они описаны в products — оставлены прежние")
        return False

    prepared = []
    for record in records:
        try:
            prepared.append((record, to_webp(base64.b64decode(record["data_base64"]))))
        except Exception as exc:
            print(f"{owner}: фото {_file_id(record)} не прочитано ({exc}) — обновление отменено")
            return False

    with transaction.atomic():
        for img in owner.images.all():
            img.image.delete(save=False)
            img.delete()
        model = owner.images.model
        for position, (record, webp) in enumerate(prepared, start=1):
            img = model(**{
                _fk_name(owner): owner,
                "file_uuid": _file_id(record),
                "version": str(record.get("version") or ""),
                "order": int(record.get("order") or position),
                "is_main": bool(record.get("is_main")),
            })
            img.image.save(f"{img.file_uuid}.webp", ContentFile(webp), save=True)
    return True
