"""토스페이먼츠 자동결제(빌링) REST API 클라이언트.

프론트는 카드 등록 화면만 띄우고 authKey를 넘긴다. TOSS_SECRET_KEY가 필요한 빌링키 교환과
결제 청구는 백엔드에서 한다.
"""

import base64

import requests
from django.conf import settings

TOSS_API_BASE = "https://api.tosspayments.com/v1"


class TossAPIError(Exception):
    """토스 API가 실패 응답(2xx가 아님)을 준 경우."""

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.code = code


def _auth_header() -> dict:
    encoded = base64.b64encode(f"{settings.TOSS_SECRET_KEY}:".encode()).decode()
    return {"Authorization": f"Basic {encoded}"}


def issue_billing_key(*, auth_key: str, customer_key: str) -> str:
    """카드 등록 뒤 받은 authKey를 billingKey로 교환한다."""
    response = requests.post(
        f"{TOSS_API_BASE}/billing/authorizations/issue",
        json={"authKey": auth_key, "customerKey": customer_key},
        headers=_auth_header(),
        timeout=10,
    )
    body = response.json()
    if response.status_code != 200:
        raise TossAPIError(body.get("message", "빌링키 발급에 실패했습니다."), body.get("code"))
    return body["billingKey"]


def charge_billing_key(
    *,
    billing_key: str,
    customer_key: str,
    amount: int,
    order_id: str,
    order_name: str,
    customer_email: str | None = None,
) -> dict:
    """billingKey로 결제를 청구한다. 첫 결제와 자동 갱신 결제가 함께 쓴다."""
    payload = {
        "customerKey": customer_key,
        "amount": amount,
        "orderId": order_id,
        "orderName": order_name,
    }
    if customer_email:
        payload["customerEmail"] = customer_email

    response = requests.post(
        f"{TOSS_API_BASE}/billing/{billing_key}",
        json=payload,
        headers=_auth_header(),
        # 토스 안내: 자동결제 승인은 최대 60초가 걸릴 수 있다.
        timeout=65,
    )
    body = response.json()
    if response.status_code != 200:
        raise TossAPIError(body.get("message", "결제 승인에 실패했습니다."), body.get("code"))
    return body


def cancel_payment(*, payment_key: str, cancel_reason: str, idempotency_key: str) -> dict:
    """승인된 결제를 전액 취소(환불)한다.

    Args:
        payment_key: 취소할 결제의 paymentKey.
        cancel_reason: 토스가 필수로 받는 취소 사유.
        idempotency_key: 같은 키로 다시 보내면 토스가 두 번 취소하지 않는다. 응답을 못 받고
            재시도할 때를 대비해 결제마다 고정된 값을 쓴다.

    Returns:
        토스 Payment 객체(status는 CANCELED).
    """
    response = requests.post(
        f"{TOSS_API_BASE}/payments/{payment_key}/cancel",
        json={"cancelReason": cancel_reason},
        headers={**_auth_header(), "Idempotency-Key": idempotency_key},
        timeout=65,
    )
    body = response.json()
    if response.status_code != 200:
        raise TossAPIError(body.get("message", "결제 취소에 실패했습니다."), body.get("code"))
    return body
