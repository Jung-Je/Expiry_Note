from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.billing.services import describe_item_limit
from apps.items.models import ExpiryItem
from apps.items.serializers import ExpiryItemSerializer
from apps.items.services import filter_items
from apps.items.services.dates import add_months
from apps.items.services.expiry_item import parse_month
from apps.items.services.occurrences import place_in_month, with_payments
from apps.items.services.stats import invalidate_item_stats_cache


class ExpiryItemListCreateView(generics.ListCreateAPIView):
    serializer_class = ExpiryItemSerializer

    def get_queryset(self):
        return filter_items(
            ExpiryItem.objects.filter(user=self.request.user),
            category=self.request.query_params.get("category"),
            status=self.request.query_params.get("status"),
            search=self.request.query_params.get("search"),
            date=self.request.query_params.get("date"),
            month=self.request.query_params.get("month"),
        )

    def list(self, request, *args, **kwargs):
        month_start = parse_month(request.query_params.get("month"))
        if month_start is None:
            return super().list(request, *args, **kwargs)

        # "이번 달" 목록: 매월/매년 항목은 다음 결제일이 아니라 그 달의 결제일로 보인다.
        # 상태 필터도 그 날짜 기준으로 적용해야 화면 표시와 어긋나지 않아서, 여기선
        # 상태 필터 없이 고른 뒤 펼친 결과에 적용한다.
        items = filter_items(
            ExpiryItem.objects.filter(user=request.user),
            category=request.query_params.get("category"),
            search=request.query_params.get("search"),
            date=request.query_params.get("date"),
            month=request.query_params.get("month"),
        )
        month_end = add_months(month_start, 1)
        entries = place_in_month(
            with_payments(items, month_start, month_end), month_start, month_end
        )
        status = request.query_params.get("status")
        if status in ExpiryItem.Status.values:
            entries = [entry for entry in entries if entry.status == status]
        return Response(self.get_serializer(entries, many=True).data)

    def perform_create(self, serializer):
        limit, message = describe_item_limit(self.request.user)
        if limit is not None and ExpiryItem.objects.filter(user=self.request.user).count() >= limit:
            raise ValidationError(message)
        serializer.save(user=self.request.user)
        invalidate_item_stats_cache(self.request.user.id)


class ExpiryItemDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ExpiryItemSerializer

    def get_queryset(self):
        # 다른 사용자의 항목은 목록에서 배제되므로 그대로 404가 된다.
        return ExpiryItem.objects.filter(user=self.request.user)

    def perform_update(self, serializer):
        serializer.save()
        invalidate_item_stats_cache(self.request.user.id)

    def perform_destroy(self, instance):
        instance.delete()
        invalidate_item_stats_cache(self.request.user.id)
