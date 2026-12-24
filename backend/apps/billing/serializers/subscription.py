from rest_framework import serializers

from apps.billing.models import Payment, Subscription
from apps.billing.services.subscription import (
    PAID_PLANS,
    PLAN_ITEM_LIMIT,
    PLAN_MONTHLY_AMOUNT,
    upgrade_charge_amount,
)


class SubscriptionSerializer(serializers.ModelSerializer):
    # apps.items는 순환 import를 피하려고 메서드 안에서 import한다.
    item_count = serializers.SerializerMethodField()
    item_limit = serializers.SerializerMethodField()
    # 지금 올리면 바로 청구될 차액. 플랜 변경 확인 창에 보여 준다. 결제 중인 구독만 값이 있다.
    upgrade_charge_amounts = serializers.SerializerMethodField()

    class Meta:
        model = Subscription
        fields = [
            "plan",
            "status",
            "customer_key",
            "current_period_end",
            "is_admin_granted",
            "pending_plan",
            "item_count",
            "item_limit",
            "upgrade_charge_amounts",
        ]
        read_only_fields = fields

    def get_item_count(self, obj: Subscription) -> int:
        from apps.items.models import ExpiryItem

        return ExpiryItem.objects.filter(user=obj.user).count()

    def get_item_limit(self, obj: Subscription) -> int | None:
        return PLAN_ITEM_LIMIT[obj.plan]

    def get_upgrade_charge_amounts(self, obj: Subscription) -> dict[str, int]:
        if (
            obj.plan not in PAID_PLANS
            or obj.status != Subscription.Status.ACTIVE
            or obj.is_admin_granted
        ):
            return {}
        return {
            plan: upgrade_charge_amount(obj, plan)
            for plan in sorted(PAID_PLANS)
            if PLAN_MONTHLY_AMOUNT[plan] > PLAN_MONTHLY_AMOUNT[obj.plan]
        }


class StartSubscriptionSerializer(serializers.Serializer):
    auth_key = serializers.CharField()
    plan = serializers.ChoiceField(choices=sorted(PAID_PLANS))


class ChangePlanSerializer(serializers.Serializer):
    plan = serializers.ChoiceField(choices=sorted(PAID_PLANS))


class AdminGrantPlanSerializer(serializers.Serializer):
    """관리자가 플랜을 줄 때의 입력. period_end를 비우면 기간 제한이 없다."""

    plan = serializers.ChoiceField(choices=Subscription.Plan.choices)
    period_end = serializers.DateField(required=False, allow_null=True)


class AdminSubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subscription
        fields = ["plan", "status", "is_admin_granted", "current_period_end"]
        read_only_fields = fields


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "amount", "status", "order_id", "paid_at", "created_at"]
        read_only_fields = fields


class AdminPaymentSerializer(serializers.ModelSerializer):
    """관리자 화면의 결제 내역(전체 사용자, 읽기 전용)."""

    user_id = serializers.IntegerField(source="subscription.user_id", read_only=True)
    user_email = serializers.EmailField(source="subscription.user.email", read_only=True)
    plan = serializers.CharField(source="subscription.plan", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "user_id",
            "user_email",
            "plan",
            "amount",
            "status",
            "order_id",
            "failure_reason",
            "refund_reason",
            "paid_at",
            "refunded_at",
            "created_at",
        ]
        read_only_fields = fields


class AdminRefundSerializer(serializers.Serializer):
    """관리자 환불 입력. end_plan이 참이면 결제 중인 유료 플랜도 바로 무료로 내린다."""

    reason = serializers.CharField(max_length=200)
    end_plan = serializers.BooleanField(default=True)
