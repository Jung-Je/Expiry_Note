from django.conf import settings
from django.db import models


class CalendarNote(models.Model):
    """일정 화면 달력에서 특정 날짜에 남기는 자유 메모.

    항목과 무관한 그 날의 메모(예: "병원 예약")다. 날짜마다 하나이고 다시 저장하면 덮어쓴다.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="calendar_notes",
    )
    date = models.DateField()
    content = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "items"
        verbose_name = "calendar note"
        verbose_name_plural = "calendar notes"
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(fields=["user", "date"], name="unique_calendar_note_per_date"),
        ]

    def __str__(self) -> str:
        return f"{self.date} ({self.user_id})"
