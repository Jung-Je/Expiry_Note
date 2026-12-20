import type { PaymentStatus } from './api'
import { PAYMENT_STATUS_LABELS } from './labels'

const BADGE_CLASS: Record<PaymentStatus, string> = {
  succeeded: 'bg-emerald-50 text-emerald-700',
  failed: 'bg-red-50 text-red-700',
  refunded: 'bg-slate-100 text-slate-600',
}

/** 결제 내역과 회원 상세가 같이 쓰는 결제 상태 배지. */
export function PaymentStatusBadge({ status }: { status: PaymentStatus }) {
  return (
    <span className={`rounded-md px-1.5 py-0.5 text-xs font-medium ${BADGE_CLASS[status]}`}>
      {PAYMENT_STATUS_LABELS[status]}
    </span>
  )
}
