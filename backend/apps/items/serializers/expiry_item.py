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
        # expiry_date보다 빨라도 막지 않는다(약정은 끝났지만 결제는 이어지는 구독).
        return _validate_year_range(value)

    def validate_notify_days_before(self, value):
        if value > MAX_NOTIFY_DAYS_BEFORE:
            raise serializers.ValidationError(f"{MAX_NOTIFY_DAYS_BEFORE} 이하로 입력하세요.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        """항목을 만들고, 지난 날짜로 등록했으면 그 결제를 기록하고 다음 결제일로 넘긴다."""
        validated_data["billing_day"] = validated_data["expiry_date"].day
        item = super().create(validated_data)
        settle_past_due(item, record_entered=True)
        return item

    @transaction.atomic
    def update(self, instance, validated_data):
        """항목을 고치면서 결제 기록과 다음 결제일을 맞춘다.

        - 결제 일(`billing_day`)은 날짜가 실제로 바뀌었을 때만 다시 맞춘다. 수정 폼은
          날짜를 늘 함께 보내서, 2월에 28일로 당겨진 상태로 메모만 고쳐도 31일 기준이
          바뀌면 안 된다.
        - 결제일이 지났는데 아직 넘기기 전(자정~00:05, 스케줄러 정지)이면 넘김 작업 대신
          지난 결제를 먼저 기록한다. 날짜나 주기를 고치면 화면에 보이던 결제 하나만
          (그 뒤 주기는 추측), 지난 날짜로 고치면 입력한 정정 하나만 남긴다.
        - 해지하면 그 전까지 지난 결제를 남기고 끝나는 날을 다음 결제일로 둔다. 결제일
          당일 해지는 갱신 전에 막은 것으로 보고 기록하지 않는다.
        - 저장 뒤 지난 날짜가 된 항목(1회성 → 매월, 해지 기간을 건너뛴 재개, 지난 날짜로
          고침)은 바로 다음 결제일로 넘긴다.
        """
        new_date = validated_data.get("expiry_date")
        date_changed = new_date is not None and new_date != instance.expiry_date
        if date_changed:
            validated_data["billing_day"] = new_date.day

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
                passed = []  # 정정한 날짜는 아래 settle_past_due가 기록한다.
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
            passed, next_date = passed_billing_dates(instance, today=today)
            if passed:
                record_payments(instance, passed[:1] if cycle_changed else passed)
                validated_data["expiry_date"] = next_date

        item = super().update(instance, validated_data)
        settle_past_due(item, record_entered=date_changed)
        return item
