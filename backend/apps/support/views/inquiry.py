from rest_framework import generics
from rest_framework.permissions import IsAdminUser

from apps.core.models import AdminActionLog
from apps.core.pagination import AdminPagination
from apps.core.services import record_admin_action
from apps.support.models import Inquiry
from apps.support.serializers import AdminInquirySerializer, InquirySerializer
from apps.support.services import create_inquiry


class InquiryListCreateView(generics.ListCreateAPIView):
    """내 문의 목록 조회(GET)와 새 문의 작성(POST).

    스팸 방지 rate는 POST에만 건다. GET까지 걸면 문의 탭을 몇 번 열기만 해도 429가 난다.
    """

    serializer_class = InquirySerializer
    throttle_scope = "support-inquiry"

    def get_throttles(self):
        if self.request.method != "POST":
            return []
        return super().get_throttles()

    def get_queryset(self):
        return Inquiry.objects.filter(user=self.request.user).order_by("-created_at")

    def perform_create(self, serializer):
        inquiry = create_inquiry(user=self.request.user, **serializer.validated_data)
        serializer.instance = inquiry


class InquiryDetailView(generics.RetrieveAPIView):
    """내 문의 한 건(내용과 답변). 답변 알림에서 들어올 때 쓰고, 남의 문의는 404다."""

    serializer_class = InquirySerializer

    def get_queryset(self):
        return Inquiry.objects.filter(user=self.request.user)


class AdminInquiryListView(generics.ListAPIView):
    """관리자 화면의 문의 목록(스태프만).

    `?answered=true|false`와 `?category=`로 좁힐 수 있고 모르는 값은 무시한다.
    """

    permission_classes = [IsAdminUser]
    serializer_class = AdminInquirySerializer
    pagination_class = AdminPagination

    def get_queryset(self):
        queryset = Inquiry.objects.select_related("user").order_by("-created_at", "-id")
        params = self.request.query_params

        answered = (params.get("answered") or "").lower()
        if answered in ("1", "true"):
            queryset = queryset.filter(is_answered=True)
        elif answered in ("0", "false"):
            queryset = queryset.filter(is_answered=False)

        category = params.get("category")
        if category in Inquiry.Category.values:
            queryset = queryset.filter(category=category)

        return queryset


class AdminInquiryDetailView(generics.RetrieveUpdateAPIView):
    """관리자가 문의 하나를 보고 답변을 달거나 고친다."""

    permission_classes = [IsAdminUser]
    serializer_class = AdminInquirySerializer
    queryset = Inquiry.objects.select_related("user").all()

    def perform_update(self, serializer):
        previous_reply = serializer.instance.reply
        inquiry = serializer.save()
        if inquiry.reply != previous_reply:
            record_admin_action(
                actor=self.request.user,
                action=AdminActionLog.Action.INQUIRY_REPLY,
                target_user=inquiry.user,
                summary=inquiry.title,
            )
