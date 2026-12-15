from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.items.models import ExpiryItem
from apps.items.models.expiry_item import MAX_DATE_YEAR, MIN_DATE_YEAR
from apps.items.services.occurrences import CYCLE_MONTHS
from apps.items.services.recurring import (
    passed_billing_dates,
    record_payments,
    settle_past_due,
)

MAX_NOTIFY_DAYS_BEFORE = 365


def _validate_year_range(value):
    if value is not None and not MIN_DATE_YEAR <= value.year <= MAX_DATE_YEAR:
        raise serializers.ValidationError(
            f"{MIN_DATE_YEAR}년부터 {MAX_DATE_YEAR}년 사이의 날짜를 입력하세요."
        )
    return value


class ExpiryItemSerializer(serializers.ModelSerializer):
    days_until_expiry = serializers.IntegerField(read_only=True)
    status = serializers.ChoiceField(choices=ExpiryItem.Status.choices, read_only=True)
    is_paid = serializers.BooleanField(read_only=True)

    class Meta:
        model = ExpiryItem
        fields = [
            "id",
            "title",
            "category",
            "expiry_date",
            "amount",
            "memo",
            "notify_days_before",
            "billing_cycle",
            "contract_end_date",
            "cancel_url",
            "is_cancelled",
            "days_until_expiry",
            "status",
            "is_paid",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_expiry_date(self, value):
        return _validate_year_range(value)

    def validate_contract_end_date(self, value):
        # 약정 종료일이 expiry_date보다 빠른 건 막지 않는다 — 약정은 이미
        # 끝났지만 매달 결제는 계속되는 구독이 실제로 있는 경우다.
        return _validate_year_range(value)

    def validate_notify_days_before(self, value):
        if value > MAX_NOTIFY_DAYS_BEFORE:
            raise serializers.ValidationError(f"{MAX_NOTIFY_DAYS_BEFORE} 이하로 입력하세요.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        validated_data["billing_day"] = validated_data["expiry_date"].day
        item = super().create(validated_data)
        settle_past_due(item, record_entered=True)
        return item

    @transaction.atomic
    def update(self, instance, validated_data):
        # 사용자가 결제일을 실제로 바꿨을 때만 결제 일을 다시 맞춘다. 수정 폼은 날짜를
        # 늘 함께 보내므로, 2월에 28일로 당겨진 상태에서 메모만 고쳐도 31일 기준이
        # 28일로 바뀌는 일을 막는다. 지난 결제는 결제 기록에 있어서 건드리지 않는다.
        new_date = validated_data.get("expiry_date")
        date_changed = new_date is not None and new_date != instance.expiry_date
        if date_changed:
            validated_data["billing_day"] = new_date.day

        # 결제일이 지났는데 아직 넘기기 전(자정~00:05, 스케줄러 정지)인 항목은 지난 결제를
        # 먼저 기록한다 — 넘김 작업이 할 일을 여기서 대신(아래에서 넘기면 넘김 작업은
        # 이 항목을 다시 보지 않는다). 결제일을 고쳐도 원래 일정에서 지나간 결제는 낸 결제다.
        # 결제일이나 주기를 고치면 화면에 보이던 그 결제일(가장 앞의 것) 하나만 남긴다 —
        # 사용자가 갖고 있던 일정으로 이미 지난 결제이고, 그 뒤 주기는 추측이다.
        today = timezone.localdate()
        cycle_changed = validated_data.get("billing_cycle", instance.billing_cycle) != (
            instance.billing_cycle
        )
        if (
            instance.billing_cycle in CYCLE_MONTHS
            and not instance.is_cancelled
            and instance.expiry_date < today
        ):
            passed = passed_billing_dates(instance, today=today)[0]
            if date_changed and new_date < today:
                # 지난 날짜로 고친 건 그 결제의 정정이다 — 입력한 날짜 하나만 남긴다
                # (아래 settle_past_due가 기록).
                passed = []
            elif date_changed or cycle_changed:
                passed = passed[:1]
            record_payments(instance, passed)

        cancelled = validated_data.get("is_cancelled")
        if (
            cancelled
            and not instance.is_cancelled
            and instance.billing_cycle in CYCLE_MONTHS
            and not date_changed
        ):
            # 해지 전에 지나간 결제(넘기기 전이었던 것)는 낸 결제로 남기고, 서비스가 끝나는
            # 날은 그 다음 결제일로 둔다. 결제일 당일 해지는 갱신 전에 막은 것으로 본다 —
            # 결제 전 알림을 받고 해지하는 게 이 앱의 쓰임이라서. 그날 결제는 기록하지 않고
            # 끝나는 날도 그날 그대로다.
            passed, next_date = passed_billing_dates(instance, today=today)
            if passed:
                # 주기를 같이 바꾸면 옛 일정의 그 뒤 주기는 추측이다(위와 같은 규칙).
                record_payments(instance, passed[:1] if cycle_changed else passed)
                validated_data["expiry_date"] = next_date

        item = super().update(instance, validated_data)
        # 지난 날짜가 된 매월/매년 항목(1회성 → 매월로 바꿈, 해지 기간에 결제일을 건너뛰고
        # 다시 켬, 지난 날짜로 고침)은 바로 다음 결제일로 넘긴다. 사용자가 지난 날짜를
        # 직접 입력했을 때만 그 결제를 기록한다.
        settle_past_due(item, record_entered=date_changed)
        return item
