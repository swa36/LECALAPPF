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
from .social import (
    SocialCallbackView,
    SocialCompleteView,
    SocialEmailView,
    SocialLinkView,
    SocialPendingView,
    SocialProvidersView,
    SocialStartView,
)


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
    path("oauth/providers/", SocialProvidersView.as_view(), name="social-providers"),
    path("oauth/pending/", SocialPendingView.as_view(), name="social-pending"),
    path("oauth/email/", SocialEmailView.as_view(), name="social-email"),
    path("oauth/complete/", SocialCompleteView.as_view(), name="social-complete"),
    path("oauth/link/", SocialLinkView.as_view(), name="social-link"),
    path("oauth/<slug:provider>/start/", SocialStartView.as_view(), name="social-start"),
    path("oauth/<slug:provider>/callback/", SocialCallbackView.as_view(), name="social-callback"),
]

cart_patterns = [
    path("", CartView.as_view(), name="detail"),
    path("items/", CartItemsView.as_view(), name="items"),
    path("items/<int:id>/", CartItemView.as_view(), name="item"),
]
