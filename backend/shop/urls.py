from django.urls import path

from .accounts import (
    CheckoutEmailStatusView,
    CsrfView,
    LoginView,
    LogoutView,
    MeView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
    RegisterView,
)
from .cart import CartItemsView, CartItemView, CartView


app_name = "shop"
urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("me/", MeView.as_view(), name="me"),
    path("password/change/", PasswordChangeView.as_view(), name="password-change"),
    path("password/reset/", PasswordResetView.as_view(), name="password-reset"),
    path("password/reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("checkout-email-status/", CheckoutEmailStatusView.as_view(), name="checkout-email-status"),
]

cart_patterns = [
    path("", CartView.as_view(), name="detail"),
    path("items/", CartItemsView.as_view(), name="items"),
    path("items/<int:id>/", CartItemView.as_view(), name="item"),
]
