from django.urls import path

from reviews.views import best_reviews, open_in_admin

app_name = "reviews"

urlpatterns = [
    path("best/", best_reviews, name="best"),
    path("admin/", open_in_admin, name="admin"),
    path("<int:pk>/admin/", open_in_admin, name="admin-review"),
]
