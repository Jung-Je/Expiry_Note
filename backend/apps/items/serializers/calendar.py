from rest_framework import serializers

from apps.items.models.expiry_item import MAX_DATE_YEAR, MIN_DATE_YEAR
from apps.items.serializers.expiry_item import ExpiryItemSerializer


class CalendarQuerySerializer(serializers.Serializer):
    # 항목 날짜로 받는 연도 범위와 같게 — 9999년 12월을 받으면 다음 달(10000년)을
    # 계산하다 500이 났다.
    year = serializers.IntegerField(
        min_value=MIN_DATE_YEAR, max_value=MAX_DATE_YEAR, required=False
    )
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)


class CalendarDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    items = ExpiryItemSerializer(many=True)


class MonthlyCalendarSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    month = serializers.IntegerField()
    days = CalendarDaySerializer(many=True)
