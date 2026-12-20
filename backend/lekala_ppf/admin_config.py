from django.contrib.admin.apps import AdminConfig


class VerifiedAdminConfig(AdminConfig):
    default_site = "lekala_ppf.verified_admin.VerifiedAdminSite"
