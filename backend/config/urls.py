"""최상위 URL 설정. 앱마다 `api/v1/` 아래 경로를 둔다."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/items/", include("apps.items.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/billing/", include("apps.billing.urls")),
    path("api/v1/support/", include("apps.support.urls")),
]
