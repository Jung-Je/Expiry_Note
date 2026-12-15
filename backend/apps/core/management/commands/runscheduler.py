"""결제일 넘김, 알림 생성, 토큰 정리, 구독 갱신을 주기적으로 돌리는 워커.

웹 프로세스와 따로 장기 실행 프로세스로 띄운다. 시스템 cron에 기대지 않아 배포 플랫폼과
무관하게 쓸 수 있다.
"""

import logging
import time

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections, connection
from django.db.migrations.executor import MigrationExecutor

logger = logging.getLogger(__name__)

# 시작할 때 한 번 돌리는 잡. 여러 번 돌려도 결과가 같은 것만 둔다.
STARTUP_CATCH_UP = ("advance_billing_dates", "generate_notifications")

# 배포 때 backend 컨테이너가 migrate하는 동안 기다리는 최대 시간(초)과 확인 간격.
MIGRATION_WAIT_SECONDS = 300
MIGRATION_POLL_SECONDS = 5


def _has_pending_migrations() -> bool:
    try:
        executor = MigrationExecutor(connection)
        return bool(executor.migration_plan(executor.loader.graph.leaf_nodes()))
    except Exception:
        logger.exception("could not check migrations")
        return True
    finally:
        close_old_connections()


def _wait_for_migrations(*, timeout: float = MIGRATION_WAIT_SECONDS) -> bool:
    """적용 안 된 마이그레이션이 없어질 때까지 기다린다.

    스케줄러는 migrate하지 않고 backend와 동시에 떠서, 새 테이블이 생기기 전에 따라잡기를
    돌리면 실패한다.

    Args:
        timeout: 기다릴 최대 시간(초).

    Returns:
        시간 안에 끝났으면 True.
    """
    deadline = time.monotonic() + timeout
    while _has_pending_migrations():
        if time.monotonic() >= deadline:
            return False
        time.sleep(MIGRATION_POLL_SECONDS)
    return True


def _run_command(name: str) -> None:
    """스케줄러 스레드에서 management command를 실행한다.

    실패해도 스케줄러는 죽지 않고 다음 스케줄에 다시 돈다. 요청 주기가 없어서 Django가
    오래된 DB 커넥션을 닫지 않으므로 실행마다 직접 닫는다.

    Args:
        name: 실행할 명령 이름.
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

        # 00:05 결제일 넘김. 9시 알림 생성이 넘긴 날짜 기준으로 돌게 먼저 한다.
        scheduler.add_job(
            _run_command,
            args=["advance_billing_dates"],
            trigger=CronTrigger(hour=0, minute=5),
            id="advance_billing_dates",
            misfire_grace_time=3600,
        )

        # 08:00 구독 갱신. 결제 실패로 무료가 된 상태가 그날 알림에 반영되게 먼저 한다.
        scheduler.add_job(
            _run_command,
            args=["renew_subscriptions"],
            trigger=CronTrigger(hour=8, minute=0),
            id="renew_subscriptions",
            misfire_grace_time=3600,
        )

        scheduler.add_job(
            _run_command,
            args=["generate_notifications"],
            trigger=CronTrigger(hour=9, minute=0),
            id="generate_notifications",
            misfire_grace_time=3600,
        )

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
        # 배포·재시작으로 00:05를 놓치면 다음 날까지 결제일이 안 넘어가서 시작할 때 따라잡는다.
        # 결제를 청구하는 renew_subscriptions는 정해진 시각에만 돈다.
        if _wait_for_migrations():
            for name in STARTUP_CATCH_UP:
                _run_command(name)
        else:
            logger.warning("migrations still pending; skipped startup catch-up")

        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            self.stdout.write("스케줄러 종료.")
