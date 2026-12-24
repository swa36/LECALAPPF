"""Кто может писать статьи. Право проверяет сервер на каждом запросе редактора."""

from rest_framework.permissions import BasePermission

PERMISSION = "blog.manage_articles"
EDITORS_GROUP = "Редактор статей"


def can_manage(user):
    # is_staff не нужен: автору статей незачем вход в админку с заказами.
    return bool(
        user and user.is_authenticated and user.is_active and user.has_perm(PERMISSION)
    )


class CanManageArticles(BasePermission):
    message = "Нет доступа к редактору статей."

    def has_permission(self, request, view):
        return can_manage(request.user)
