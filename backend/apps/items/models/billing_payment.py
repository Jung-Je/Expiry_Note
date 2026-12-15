from django.db import models


class BillingPayment(models.Model):
    """매월/매년 항목의 지나간 결제 한 건.

    다음 결제일에서 거꾸로 계산하면 결제일을 바꾸거나 해지했다 다시 켤 때 과거가 달라져서,
    결제일이 지날 때 그 날짜와 그때 금액을 남긴다. 통계·달력은 지난 결제를 이 기록으로만
    보여 준다.
    """

    item = models.ForeignKey("items.ExpiryItem", on_delete=models.CASCADE, related_name="payments")
    paid_on = models.DateField()
    amount = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["paid_on"]
        constraints = [
            models.UniqueConstraint(fields=["item", "paid_on"], name="unique_payment_per_day"),
        ]

    def __str__(self) -> str:
        return f"{self.item_id} {self.paid_on}"
