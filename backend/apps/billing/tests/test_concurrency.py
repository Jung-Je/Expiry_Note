"""같은 사용자의 결제 요청이 동시에 와도 한 번만 청구되는지.

실제 DB 행 잠금을 봐야 해서 transaction=True로 테스트마다 커밋하고, 스레드마다 따로 연결한다.
"""

import threading
import time
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.db import connection
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import Payment, Subscription
from apps.billing.services import SubscriptionError, change_plan, get_or_create_subscription


def _run_concurrently(target, times):
    barrier = threading.Barrier(times)
    errors = []

    def worker():
        barrier.wait()
        try:
            target()
        except SubscriptionError as exc:
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(times)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return errors


def _slow_charge(**kwargs):
    # 앞 요청이 청구하는 동안 뒤 요청이 들어오게 한다.
    time.sleep(0.3)
    return {"paymentKey": f"pk-{kwargs['order_id']}"}


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_upgrades_charge_the_difference_once():
    user = User.objects.create_user(email="race@example.com", password="a-strong-pass-1", name="x")
    subscription = get_or_create_subscription(user)
    subscription.plan = Subscription.Plan.BASIC
    subscription.status = Subscription.Status.ACTIVE
    subscription.billing_key = "billing-key-123"
    subscription.current_period_end = timezone.localdate() + timedelta(days=15)
    subscription.save()

    with patch(
        "apps.billing.services.subscription.charge_billing_key", side_effect=_slow_charge
    ) as mock_charge:
        errors = _run_concurrently(lambda: change_plan(user, plan=Subscription.Plan.PRO), 2)

    assert mock_charge.call_count == 1
    assert Payment.objects.filter(status=Payment.Status.SUCCEEDED).count() == 1
    assert [str(e) for e in errors] == ["이미 이용 중인 요금제입니다."]
    subscription.refresh_from_db()
    assert subscription.plan == Subscription.Plan.PRO
