"""최상위 URL 설정. 앱마다 `api/v1/` 아래 경로를 둔다."""

from django.contrib import admin
from django.urls import include, path

from apps.core.views.admin_login import admin_login

urlpatterns = [
    # admin.site.urls보다 먼저 와야 로그인 요청이 실패 횟수 제한을 거친다.
    path("admin/login/", admin_login, name="admin-login"),
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/items/", include("apps.items.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/billing/", include("apps.billing.urls")),
    path("api/v1/support/", include("apps.support.urls")),
]
