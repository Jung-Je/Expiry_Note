from django.db import models


class BillingPayment(models.Model):
    """매월/매년 항목의 지나간 결제 한 건.

    항목에는 다음 결제일 하나만 있어서, 지난 결제를 거기서 거꾸로 계산하면 결제일을
    바꾸거나 해지했다 다시 켜는 순간 과거가 달라진다. 그래서 결제일이 지나갈 때
    (services/recurring.py) 그 날짜와 그때의 금액을 여기에 남기고, 통계·달력·"이번 달"
    목록은 지난 결제를 이 기록으로만 보여 준다(services/occurrences.py).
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
