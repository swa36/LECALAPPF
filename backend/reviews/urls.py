from django.urls import path

from reviews.views import best_reviews

app_name = "reviews"

urlpatterns = [path("best/", best_reviews, name="best")]
