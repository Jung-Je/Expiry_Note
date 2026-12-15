from rest_framework import serializers

from apps.support.models import Inquiry
from apps.support.services import notify_inquiry_answered


class InquirySerializer(serializers.ModelSerializer):
    """사용자가 문의를 보내거나 내 문의 내역을 볼 때 쓴다. 관리자 답변도 함께 내려간다."""

    class Meta:
        model = Inquiry
        fields = ["id", "category", "title", "content", "reply", "is_answered", "created_at"]
        read_only_fields = ["id", "reply", "is_answered", "created_at"]


class AdminInquirySerializer(serializers.ModelSerializer):
    """관리자 화면용. reply만 고칠 수 있고, is_answered는 reply에 맞춰 바뀐다."""

    user_id = serializers.IntegerField(read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.CharField(source="user.name", read_only=True)

    class Meta:
        model = Inquiry
        fields = [
            "id",
            "user_id",
            "user_email",
            "user_name",
            "category",
            "title",
            "content",
            "reply",
            "is_answered",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "user_id",
            "user_email",
            "user_name",
            "category",
            "title",
            "content",
            "is_answered",
            "created_at",
        ]

    def update(self, instance: Inquiry, validated_data: dict) -> Inquiry:
        was_answered = instance.is_answered
        if "reply" in validated_data:
            instance.reply = validated_data["reply"]
            instance.is_answered = bool(instance.reply.strip())
        instance.save()
        # 처음 답변할 때만 알림을 보낸다(오타 수정엔 다시 보내지 않음).
        if instance.is_answered and not was_answered:
            notify_inquiry_answered(instance)
        return instance
