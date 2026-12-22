from django.urls import path

from apps.accounts.views import (
    AdminUserDetailView,
    AdminUserEmailVerifyView,
    AdminUserListView,
    AdminUserPasswordResetView,
    ChangePasswordView,
    EmailVerificationConfirmView,
    EmailVerificationResendView,
    KakaoLoginView,
    LoginView,
    LogoutView,
    MeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    SignupView,
    TokenRefreshView,
)

urlpatterns = [
    path("signup/", SignupView.as_view(), name="auth-signup"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("token/refresh/", TokenRefreshView.as_view(), name="auth-token-refresh"),
    path("email/verify/", EmailVerificationConfirmView.as_view(), name="auth-email-verify"),
    path(
        "email/verify/resend/",
        EmailVerificationResendView.as_view(),
        name="auth-email-verify-resend",
    ),
    path("password/reset/", PasswordResetRequestView.as_view(), name="auth-password-reset"),
    path(
        "password/reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="auth-password-reset-confirm",
    ),
    path("password/change/", ChangePasswordView.as_view(), name="auth-password-change"),
    path("kakao/login/", KakaoLoginView.as_view(), name="auth-kakao-login"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("admin/users/", AdminUserListView.as_view(), name="auth-admin-users"),
    path("admin/users/<int:pk>/", AdminUserDetailView.as_view(), name="auth-admin-user-detail"),
    path(
        "admin/users/<int:pk>/verify-email/",
        AdminUserEmailVerifyView.as_view(),
        name="auth-admin-user-verify-email",
    ),
    path(
        "admin/users/<int:pk>/password-reset/",
        AdminUserPasswordResetView.as_view(),
        name="auth-admin-user-password-reset",
    ),
]
