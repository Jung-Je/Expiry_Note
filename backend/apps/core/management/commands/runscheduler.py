"""배포 플랫폼과 무관하게 결제일 넘김/알림 생성/토큰 정리/구독 갱신을 주기적으로
실행하는 워커.

manage.py runserver(웹 프로세스)와는 별개로, 이 커맨드 하나를 독립된
장기 실행 프로세스로 띄우면 된다 — Docker의 별도 서비스, systemd 유닛,
Heroku/Render 같은 곳의 worker 프로세스, 그냥 서버에서 `nohup ... &`로
띄워도 전부 동일하게 동작한다. 시스템 cron에 기능이 얽매이지 않아 배포
플랫폼이 뭐로 정해지든 그대로 쓸 수 있다(플랫폼이 자체 cron 기능을
제공하면 대신 `generate_notifications`/`flushexpiredtokens`/
`renew_subscriptions`를 직접 스케줄링해도 되고, 이 워커를 안 띄워도
무방하다).
"""

import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections

logger = logging.getLogger(__name__)


def _run_command(name: str) -> None:
    """스케줄러 스레드에서 management command를 실행한다.

    실패해도 스케줄러 자체는 죽지 않고 다음 스케줄에 다시 시도한다. 이
    프로세스는 요청/응답 주기가 없어서 Django가 알아서 오래된 DB 커넥션을
    정리해주지 않으므로, 매 실행 뒤 직접 정리한다.
    """
    try:
        call_command(name)
    except Exception:
        logger.exception("scheduled command '%s' failed", name)
    finally:
        close_old_connections()


class Command(BaseCommand):
    help = (
        "advance_billing_dates/generate_notifications/flushexpiredtokens/renew_subscriptions을 "
        "주기적으로 실행하는 독립 워커 프로세스를 시작한다(Ctrl+C로 종료)."
    )

    def handle(self, *args, **options):
        scheduler = BlockingScheduler(timezone=settings.TIME_ZONE)

        # 매일 자정 직후 — 결제일이 지난 매월/매년 항목을 다음 결제일로 넘긴다.
        # 아침에 화면을 열었을 때 이미 "만료됨"이 아니라 다음 결제일로 보이고,
        # 오전 9시 알림 생성도 넘긴 날짜 기준으로 돈다.
        scheduler.add_job(
            _run_command,
            args=["advance_billing_dates"],
            trigger=CronTrigger(hour=0, minute=5),
            id="advance_billing_dates",
            misfire_grace_time=3600,
        )

        # 매일 오전 8시 — 오늘이 결제 예정일인 유료 구독을 갱신 청구한다.
        # generate_notifications보다 먼저 돌려서, 결제 실패로 무료 전환된
        # 상태가 그날의 알림 생성에도 반영되게 한다.
        scheduler.add_job(
            _run_command,
            args=["renew_subscriptions"],
            trigger=CronTrigger(hour=8, minute=0),
            id="renew_subscriptions",
            misfire_grace_time=3600,
        )

        # 매일 오전 9시 — 오늘이 만료 D-day(notify_days_before)인 항목의
        # 인앱 알림을 생성한다. 여러 번 실행해도 항목+만료일 조합으로는
        # 중복 생성되지 않는다(Notification의 unique_together).
        scheduler.add_job(
            _run_command,
            args=["generate_notifications"],
            trigger=CronTrigger(hour=9, minute=0),
            id="generate_notifications",
            misfire_grace_time=3600,
        )

        # 매주 월요일 새벽 3시 — 만료된 JWT 블랙리스트/outstanding 토큰 정리.
        scheduler.add_job(
            _run_command,
            args=["flushexpiredtokens"],
            trigger=CronTrigger(day_of_week="mon", hour=3, minute=0),
            id="flushexpiredtokens",
            misfire_grace_time=3600,
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"스케줄러 시작 (timezone={settings.TIME_ZONE}) — "
                "advance_billing_dates 매일 00:05, "
                "renew_subscriptions 매일 08:00, "
                "generate_notifications 매일 09:00, "
                "flushexpiredtokens 매주 월요일 03:00. Ctrl+C로 종료."
            )
        )
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            self.stdout.write("스케줄러 종료.")
