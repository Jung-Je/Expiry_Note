import logging
from smtplib import SMTPException

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.serializers import AdminUserSerializer
from apps.accounts.services import send_password_reset_link
from apps.core.models import AdminActionLog
from apps.core.pagination import AdminPagination
from apps.core.services import record_admin_action

logger = logging.getLogger(__name__)

# 구독 행이 없는 사용자도 무료라 단순 필드 비교로는 안 되고 따로 처리한다.
_PLAN_VALUES = {"free", "basic", "pro"}
_TRUE_VALUES = {"1", "true"}
_FALSE_VALUES = {"0", "false"}


class AdminUserListView(generics.ListAPIView):
    """관리자 화면의 회원 목록(스태프만, 조회만).

    `?search=`(이메일·이름), `?plan=`, `?signup_source=`, `?is_active=`로 함께 좁힐 수
    있다. 모르는 값은 무시한다.
    """

    permission_classes = [IsAdminUser]
    serializer_class = AdminUserSerializer
    pagination_class = AdminPagination

    def get_queryset(self):
        queryset = User.objects.select_related("subscription").order_by("-date_joined", "-id")
        params = self.request.query_params

        search = params.get("search")
        if search:
            queryset = queryset.filter(Q(email__icontains=search) | Q(name__icontains=search))

        plan = params.get("plan")
        if plan == "free":
            queryset = queryset.filter(Q(subscription__isnull=True) | Q(subscription__plan="free"))
        elif plan in _PLAN_VALUES:
            queryset = queryset.filter(subscription__plan=plan)

        signup_source = params.get("signup_source")
        if signup_source in User.SignupSource.values:
            queryset = queryset.filter(signup_source=signup_source)

        is_active = (params.get("is_active") or "").lower()
        if is_active in _TRUE_VALUES:
            queryset = queryset.filter(is_active=True)
        elif is_active in _FALSE_VALUES:
            queryset = queryset.filter(is_active=False)

        return queryset


class AdminUserDetailView(generics.RetrieveUpdateAPIView):
    """회원 상세 조회와 is_active 토글(비활성화/재활성화).

    관리자를 실수로 잠그지 않게 관리자 계정과 본인 계정은 바꿀 수 없다.
    """

    permission_classes = [IsAdminUser]
    serializer_class = AdminUserSerializer
    queryset = User.objects.select_related("subscription")

    def perform_update(self, serializer):
        instance = serializer.instance
        if instance.is_staff or instance.is_superuser:
            raise ValidationError("관리자 계정은 여기서 상태를 바꿀 수 없습니다.")
        if instance == self.request.user:
            raise ValidationError("본인 계정은 여기서 상태를 바꿀 수 없습니다.")

        was_active = instance.is_active
        user = serializer.save()
        if user.is_active != was_active:
            record_admin_action(
                actor=self.request.user,
                action=(
                    AdminActionLog.Action.USER_REACTIVATE
                    if user.is_active
                    else AdminActionLog.Action.USER_DEACTIVATE
                ),
                target_user=user,
            )


class AdminUserEmailVerifyView(APIView):
    """인증 메일을 받지 못한 회원을 관리자가 인증 완료로 바꾼다(스태프만).

    되돌리는 기능은 없다. 이미 인증된 계정이면 바꾸지 않고 기록도 남기지 않는다.
    """

    permission_classes = [IsAdminUser]

    def post(self, request, pk: int):
        user = get_object_or_404(User.objects.select_related("subscription"), pk=pk)
        if not user.has_real_email:
            raise ValidationError("카카오에서 이메일을 받지 않은 계정이라 인증할 주소가 없습니다.")
        if not user.is_email_verified:
            user.is_email_verified = True
            user.save(update_fields=["is_email_verified"])
            record_admin_action(
                actor=request.user,
                action=AdminActionLog.Action.USER_EMAIL_VERIFY,
                target_user=user,
            )
        return Response(AdminUserSerializer(user).data)


class AdminUserPasswordResetView(APIView):
    """관리자가 회원에게 비밀번호 재설정 메일을 보낸다(스태프만).

    관리자는 비밀번호를 직접 정하지 않는다. 회원이 메일의 링크로 새 비밀번호를 정한다.
    비밀번호가 없는 소셜 가입 계정과 비활성 계정에는 보내지 않는다.
    """

    permission_classes = [IsAdminUser]

    def post(self, request, pk: int):
        user = get_object_or_404(User, pk=pk)
        if not user.has_usable_password():
            raise ValidationError("소셜 로그인으로 가입해 비밀번호가 없는 계정입니다.")
        if not user.is_active:
            raise ValidationError("비활성 계정입니다. 먼저 재활성화해주세요.")

        try:
            send_password_reset_link(user)
        except (SMTPException, OSError):
            logger.exception("관리자 비밀번호 재설정 메일 발송 실패 (user_id=%s)", user.pk)
            return Response(
                {"detail": "메일을 보내지 못했습니다. 잠시 후 다시 시도해주세요."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        record_admin_action(
            actor=request.user,
            action=AdminActionLog.Action.PASSWORD_RESET_SEND,
            target_user=user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
