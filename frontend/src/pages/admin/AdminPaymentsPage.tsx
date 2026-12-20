import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Modal } from '../../components/ui/Modal'
import { Pagination } from '../../components/ui/Pagination'
import { ADMIN_PAGE_SIZE } from '../../features/admin/api'
import { extractErrorMessage } from '../../lib/api'
import type { AdminPayment } from '../../features/admin/api'
import { useAdminOverviewQuery, useAdminPaymentsQuery, useRefundPaymentMutation } from '../../features/admin/hooks'
import {
  formatDateTime,
  parsePage,
  PAYMENT_STATUS_LABELS,
  PAYMENT_STATUS_VALUES,
  pickAllowed,
  PLAN_LABELS,
} from '../../features/admin/labels'
import { PaymentStatusBadge } from '../../features/admin/PaymentCells'
import { formatAmount } from '../../features/items/format'

const selectClass =
  'rounded-lg border border-slate-200 bg-surface px-3.5 py-2.5 text-sm text-slate-700 outline-none focus:border-brand'

const REFUND_REASON_MAX_LENGTH = 200

type FilterKey = 'search' | 'status'

/** 환불 사유와 플랜 처리 방식을 받는 확인 창. 토스에 바로 취소를 요청하므로 되돌릴 수 없다. */
function RefundDialog({ payment, onClose }: { payment: AdminPayment; onClose: () => void }) {
  const [reason, setReason] = useState('')
  const [endPlan, setEndPlan] = useState(true)
  const refund = useRefundPaymentMutation()
  const trimmedReason = reason.trim()

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!trimmedReason) return
    refund.mutate({ id: payment.id, reason: trimmedReason, endPlan }, { onSuccess: onClose })
  }

  return (
    <Modal onClose={refund.isPending ? () => {} : onClose}>
      <form onSubmit={handleSubmit}>
        <h2 className="text-lg font-semibold text-slate-900">결제 환불</h2>
        <p className="mt-2 text-sm text-slate-500">
          {payment.user_email}의 {formatAmount(payment.amount)} 결제를 전액 환불합니다. 토스페이먼츠에 바로 취소를
          요청하므로 되돌릴 수 없습니다.
        </p>

        <label className="mt-4 block text-sm font-medium text-slate-700" htmlFor="refund-reason">
          환불 사유
        </label>
        <textarea
          id="refund-reason"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          maxLength={REFUND_REASON_MAX_LENGTH}
          rows={3}
          placeholder="예: 회원 요청으로 환불"
          className="mt-1.5 w-full rounded-lg border border-slate-200 bg-surface px-3.5 py-2.5 text-sm outline-none focus:border-brand"
        />
        <p className="mt-1 text-xs text-slate-400">토스페이먼츠 취소 사유와 결제 기록에 남습니다.</p>

        <label className="mt-4 flex items-start gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={endPlan}
            onChange={(e) => setEndPlan(e.target.checked)}
            className="mt-0.5"
          />
          <span>
            요금제도 바로 무료로 내리기
            <span className="mt-0.5 block text-xs text-slate-400">
              끄면 지금 요금제와 다음 결제일이 그대로 남습니다. 관리자가 부여한 플랜은 어느 쪽이든 바뀌지 않습니다.
            </span>
          </span>
        </label>

        {refund.isError && <p className="mt-3 text-sm text-red-600">{extractErrorMessage(refund.error, '환불하지 못했습니다. 잠시 후 다시 시도해주세요.')}</p>}

        <div className="mt-6 flex gap-3">
          <button
            type="button"
            onClick={onClose}
            disabled={refund.isPending}
            className="h-10 flex-1 rounded-lg border border-slate-200 px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
          >
            취소
          </button>
          <button
            type="submit"
            disabled={!trimmedReason || refund.isPending}
            className="h-10 flex-1 rounded-lg bg-danger px-4 text-sm font-medium text-white transition-colors hover:bg-danger-hover disabled:opacity-50"
          >
            {refund.isPending ? '환불 중...' : '환불하기'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

export function AdminPaymentsPage() {
  // 개요의 "최근 결제 실패" 카드와 회원 상세가 `?status=failed`, `?search=이메일`로 들어온다.
  const [searchParams, setSearchParams] = useSearchParams()
  const search = searchParams.get('search') ?? ''
  const status = pickAllowed(searchParams.get('status'), PAYMENT_STATUS_VALUES)
  const page = parsePage(searchParams.get('page'))
  const [refundTarget, setRefundTarget] = useState<AdminPayment | null>(null)

  const { data, isLoading, isError } = useAdminPaymentsQuery({ search, status, page })
  // 목록은 한 페이지씩만 받으므로 합계는 여기서 더하지 않고 개요 집계를 쓴다.
  const { data: overview } = useAdminOverviewQuery()
  const payments = data?.results
  const hasFilter = Boolean(search || status)

  function setFilter(key: FilterKey, value: string) {
    const next = new URLSearchParams(searchParams)
    if (value) {
      next.set(key, value)
    } else {
      next.delete(key)
    }
    next.delete('page')
    setSearchParams(next, { replace: true })
  }

  function setPage(nextPage: number) {
    const next = new URLSearchParams(searchParams)
    if (nextPage > 1) {
      next.set('page', String(nextPage))
    } else {
      next.delete('page')
    }
    setSearchParams(next)
  }

  return (
    <div>
      <h1 className="text-2xl font-bold text-slate-900">결제 내역</h1>
      <p className="mt-1 text-sm text-slate-500">
        {hasFilter ? '조건에 맞는 결제' : '총'} {data?.count ?? 0}건 · 성공 결제 합계{' '}
        {formatAmount(overview?.revenue.total ?? 0)}
      </p>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <input
          type="text"
          value={search}
          onChange={(e) => setFilter('search', e.target.value)}
          placeholder="회원 이메일 또는 주문번호로 검색"
          aria-label="회원 이메일 또는 주문번호로 검색"
          className="w-full max-w-sm rounded-lg border border-slate-200 bg-surface px-3.5 py-2.5 text-sm outline-none focus:border-brand"
        />
        <select
          value={status ?? ''}
          onChange={(e) => setFilter('status', e.target.value)}
          aria-label="결제 상태"
          className={selectClass}
        >
          <option value="">모든 상태</option>
          {PAYMENT_STATUS_VALUES.map((value) => (
            <option key={value} value={value}>
              {PAYMENT_STATUS_LABELS[value]}
            </option>
          ))}
        </select>
        {hasFilter && (
          <button
            type="button"
            onClick={() => setSearchParams({}, { replace: true })}
            className="text-sm font-medium text-brand hover:text-brand-hover"
          >
            필터 초기화
          </button>
        )}
      </div>

      <div className="mt-4 overflow-x-auto rounded-2xl border border-slate-200 bg-surface">
        <table className="w-full min-w-[820px] text-left text-sm">
          <thead>
            <tr className="border-b border-slate-100 text-slate-500">
              <th className="px-4 py-3 font-medium">회원</th>
              <th className="px-4 py-3 font-medium">플랜</th>
              <th className="px-4 py-3 font-medium">금액</th>
              <th className="px-4 py-3 font-medium">상태</th>
              <th className="px-4 py-3 font-medium">주문번호</th>
              <th className="px-4 py-3 font-medium">결제일시</th>
              <th className="px-4 py-3 font-medium">
                <span className="sr-only">작업</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-slate-500">
                  불러오는 중...
                </td>
              </tr>
            )}
            {isError && (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-red-600">
                  결제 내역을 불러오지 못했습니다. 잠시 후 다시 시도해주세요.
                </td>
              </tr>
            )}
            {!isLoading && !isError && payments?.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-slate-500">
                  {hasFilter ? '조건에 맞는 결제가 없습니다.' : '결제 내역이 없습니다.'}
                </td>
              </tr>
            )}
            {payments?.map((payment) => (
              <tr key={payment.id} className="border-b border-slate-50 last:border-0">
                <td className="px-4 py-3">
                  <Link to={`/admin/users/${payment.user_id}`} className="text-slate-900 hover:text-brand">
                    {payment.user_email}
                  </Link>
                </td>
                <td className="px-4 py-3 text-slate-700">{PLAN_LABELS[payment.plan]}</td>
                <td className="px-4 py-3 text-slate-700">{formatAmount(payment.amount)}</td>
                <td className="px-4 py-3">
                  <PaymentStatusBadge status={payment.status} />
                  {payment.status === 'failed' && payment.failure_reason && (
                    <p className="mt-1 text-xs text-slate-400">{payment.failure_reason}</p>
                  )}
                  {payment.status === 'refunded' && (
                    <p className="mt-1 text-xs text-slate-400">
                      {payment.refunded_at && formatDateTime(payment.refunded_at)}
                      {payment.refund_reason && ` · ${payment.refund_reason}`}
                    </p>
                  )}
                </td>
                <td className="px-4 py-3 text-slate-500">{payment.order_id}</td>
                <td className="px-4 py-3 text-slate-500">
                  {payment.paid_at ? formatDateTime(payment.paid_at) : '-'}
                </td>
                <td className="px-4 py-3 text-right">
                  {payment.status === 'succeeded' && (
                    <button
                      type="button"
                      onClick={() => setRefundTarget(payment)}
                      className="text-sm font-medium text-red-600 hover:text-red-700"
                    >
                      환불
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Pagination page={page} pageSize={ADMIN_PAGE_SIZE} totalCount={data?.count ?? 0} onChange={setPage} />

      {refundTarget && <RefundDialog payment={refundTarget} onClose={() => setRefundTarget(null)} />}
    </div>
  )
}
