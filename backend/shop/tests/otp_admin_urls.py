"""Админка с обязательным одноразовым кодом — для тестов, независимо от ADMIN_REQUIRE_OTP."""

from django.urls import path

from lekala_ppf.verified_admin import VerifiedAdminSite

urlpatterns = [path("admin/", VerifiedAdminSite().urls)]
