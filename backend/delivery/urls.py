from django.urls import path

from .views import CalculateView, GeolocateView, OptionsView, PointsView, SuggestAddressView, SuggestCitiesView


app_name = "delivery"
urlpatterns = [
    path("options/", OptionsView.as_view(), name="options"),
    path("suggest-cities/", SuggestCitiesView.as_view(), name="suggest-cities"),
    path("suggest-address/", SuggestAddressView.as_view(), name="suggest-address"),
    path("geolocate/", GeolocateView.as_view(), name="geolocate"),
    path("points/", PointsView.as_view(), name="points"),
    path("calculate/", CalculateView.as_view(), name="calculate"),
]
