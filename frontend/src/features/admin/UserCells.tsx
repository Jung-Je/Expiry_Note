import { format } from 'date-fns'
import { useState } from 'react'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { Modal } from '../../components/ui/Modal'
import { extractErrorMessage } from '../../lib/api'
import type { AdminPlan, AdminUser } from './api'
import {
  useGrantUserPlanMutation,
  useSendPasswordResetMutation,
  useSetUserActiveMutation,
  useVerifyUserEmailMutation,
} from './hooks'
import { PLAN_LABELS, planNote } from './labels'

// 회원 목록과 회원 상세 화면이 같이 쓰는 요금제 변경·계정 상태 변경 조작과,
// 회원 상세의 이메일 인증 처리·비밀번호 재설정 메일 발송.

const PLAN_OPTIONS: { value: AdminPlan; description: string }[] = [
  { value: 'free', description: '항목 5개' },
  { value: 'basic', description: '항목 15개' },
  { value: 'pro', description: '항목 1,000개' },
]

const PLAN_BADGE_STYLES: Record<AdminPlan, string> = {
  free: 'bg-slate-100 text-slate-600',
  basic: 'bg-brand-light text-brand',
  pro: 'bg-panel text-white',
}

function GrantPlanModal({ user, onClose }: { user: AdminUser; onClose: () => void }) {
  const [plan, setPlan] = useState<AdminPlan>(user.plan)
  // 관리자가 부여했던 종료일만 이어받는다 — 결제 중인 구독의 날짜는 다음 결제일이라 뜻이 다르다.
  const [periodEnd, setPeriodEnd] = useState(
    user.is_plan_admin_granted ? (user.plan_period_end ?? '') : '',
  )
  const [error, setError] = useState<string | null>(null)
  const { mutate, isPending } = useGrantUserPlanMutation()

  const today = format(new Date(), 'yyyy-MM-dd')
  const isPaidPlan = plan !== 'free'
  // 실제로 결제 중인 구독을 덮어쓰면 자동 결제가 멈춘다는 걸 알려준다.
  const isOverwritingPaidSubscription = user.plan !== 'free' && !user.is_plan_admin_granted

  function handleSave() {
    setError(null)
    mutate(
      { id: user.id, plan, periodEnd: isPaidPlan && periodEnd ? periodEnd : null },
      {
        onSuccess: onClose,
        onError: (mutationError) =>
          setError(extractErrorMessage(mutationError, '요금제를 바꾸지 못했습니다. 입력 값을 확인해주세요.')),
      },
    )
  }

  return (
    <Modal onClose={onClose}>
      <h2 className="text-lg font-semibold text-slate-900">요금제 변경</h2>
      <p className="mt-1 text-sm text-slate-500">{user.email}</p>

      <div className="mt-4 flex flex-col gap-2">
        {PLAN_OPTIONS.map((option) => (
          <label
            key={option.value}
            className={`flex cursor-pointer items-center justify-between rounded-lg border px-3.5 py-2.5 text-sm transition-colors ${
              plan === option.value ? 'border-brand bg-brand-light' : 'border-slate-200 hover:bg-slate-50'
            }`}
          >
            <span className="flex items-center gap-2.5">
              <input
                type="radio"
                name="plan"
                value={option.value}
                checked={plan === option.value}
                onChange={() => setPlan(option.value)}
                className="accent-brand"
              />
              <span className="font-medium text-slate-900">{PLAN_LABELS[option.value]}</span>
            </span>
            <span className="text-slate-500">{option.description}</span>
          </label>
        ))}
      </div>

      {isPaidPlan && (
        <div className="mt-4 flex flex-col gap-1">
          <label htmlFor="plan-period-end" className="text-sm font-medium text-slate-700">
            종료일(선택)
          </label>
          <input
            id="plan-period-end"
            type="date"
            min={today}
            value={periodEnd}
            onChange={(event) => setPeriodEnd(event.target.value)}
            className="rounded-lg border border-slate-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none"
          />
          <p className="text-xs text-slate-500">
            {periodEnd
              ? `${periodEnd}까지 유지되고 다음 날 무료 플랜으로 돌아갑니다.`
              : '비워두면 다시 바꿀 때까지 계속 유지됩니다.'}
          </p>
        </div>
      )}

      <p className="mt-4 text-xs text-slate-500">결제 없이 바로 적용됩니다.</p>
      {isOverwritingPaidSubscription && (
        <p className="mt-1 text-xs text-amber-600">
          이 회원은 결제 중인 구독이 있습니다. 저장하면 자동 결제가 멈춥니다.
        </p>
      )}
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}

      <div className="mt-5 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
        >
          취소
        </button>
        <button
          type="button"
          onClick={handleSave}
          disabled={isPending}
          className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-on-brand transition-colors hover:bg-brand-hover disabled:opacity-50"
        >
          저장
        </button>
      </div>
    </Modal>
  )
}

export function UserPlanCell({ user }: { user: AdminUser }) {
  const [isEditing, setIsEditing] = useState(false)
  const note = planNote(user)

  return (
    <>
      <div className="flex items-center gap-2">
        <span className={`rounded-md px-1.5 py-0.5 text-xs font-medium ${PLAN_BADGE_STYLES[user.plan]}`}>
          {PLAN_LABELS[user.plan]}
        </span>
        <button
          type="button"
          onClick={() => setIsEditing(true)}
          className="text-xs font-medium text-brand hover:text-brand-hover"
        >
          변경
        </button>
      </div>
      {note && <p className="mt-1 text-xs text-slate-500">{note}</p>}
      {isEditing && <GrantPlanModal user={user} onClose={() => setIsEditing(false)} />}
    </>
  )
}

export function UserStatusBadge({ user }: { user: AdminUser }) {
  return (
    <span
      className={`rounded-md px-1.5 py-0.5 text-xs font-medium ${
        user.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'
      }`}
    >
      {user.is_active ? '활성' : '비활성'}
    </span>
  )
}

export function UserActionCell({ user }: { user: AdminUser }) {
  const [isConfirming, setIsConfirming] = useState(false)
  const { mutate, isPending } = useSetUserActiveMutation()

  if (user.is_staff) {
    return <span className="text-xs text-slate-400">관리자</span>
  }

  if (!user.is_active) {
    return (
      <button
        type="button"
        onClick={() => mutate({ id: user.id, isActive: true })}
        disabled={isPending}
        className="text-xs font-medium text-brand hover:text-brand-hover disabled:opacity-50"
      >
        재활성화
      </button>
    )
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setIsConfirming(true)}
        className="text-xs font-medium text-red-600 hover:text-red-500"
      >
        비활성화
      </button>
      {isConfirming && (
        <ConfirmDialog
          title="이 회원을 비활성화할까요?"
          description={`${user.email} 계정이 더 이상 로그인할 수 없게 됩니다. 나중에 다시 활성화할 수 있어요.`}
          confirmLabel="비활성화"
          isConfirming={isPending}
          onConfirm={() => {
            mutate(
              { id: user.id, isActive: false },
              { onSuccess: () => setIsConfirming(false) },
            )
          }}
          onCancel={() => setIsConfirming(false)}
        />
      )}
    </>
  )
}

/** 되돌리기 어렵지만 파괴적이지는 않은 조작의 확인 창. ConfirmDialog는 빨간 경고용이라 따로 둔다. */
function ActionConfirmModal({
  title,
  description,
  confirmLabel,
  error,
  isPending,
  onConfirm,
  onClose,
}: {
  title: string
  description: string
  confirmLabel: string
  error: string | null
  isPending: boolean
  onConfirm: () => void
  onClose: () => void
}) {
  return (
    <Modal onClose={onClose}>
      <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
      <p className="mt-2 text-sm text-slate-500">{description}</p>
      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      <div className="mt-5 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
        >
          취소
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={isPending}
          className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-on-brand transition-colors hover:bg-brand-hover disabled:opacity-50"
        >
          {confirmLabel}
        </button>
      </div>
    </Modal>
  )
}

export function UserEmailVerifyCell({ user }: { user: AdminUser }) {
  const [isConfirming, setIsConfirming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { mutate, isPending } = useVerifyUserEmailMutation()

  if (user.is_email_verified) {
    return <span>완료</span>
  }
  if (!user.can_receive_email) {
    return <span className="text-xs text-slate-400">미완료 · 받을 주소 없음(카카오)</span>
  }

  function close() {
    setIsConfirming(false)
    setError(null)
  }

  return (
    <>
      <span className="flex items-center justify-end gap-2">
        미완료
        <button
          type="button"
          onClick={() => setIsConfirming(true)}
          className="text-xs font-medium text-brand hover:text-brand-hover"
        >
          인증 처리
        </button>
      </span>
      {isConfirming && (
        <ActionConfirmModal
          title="이메일을 인증 완료로 바꿀까요?"
          description={`${user.email} 주소를 회원이 실제로 쓰는지 확인한 뒤에만 바꿔주세요. 되돌릴 수 없습니다.`}
          confirmLabel="인증 처리"
          error={error}
          isPending={isPending}
          onConfirm={() =>
            mutate(user.id, {
              onSuccess: close,
              onError: (mutationError) =>
                setError(extractErrorMessage(mutationError, '인증 상태를 바꾸지 못했습니다.')),
            })
          }
          onClose={close}
        />
      )}
    </>
  )
}

export function UserPasswordResetCell({ user }: { user: AdminUser }) {
  const [isConfirming, setIsConfirming] = useState(false)
  const [isSent, setIsSent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { mutate, isPending } = useSendPasswordResetMutation()

  if (!user.has_password) {
    return <span className="text-xs text-slate-400">비밀번호 없음(소셜 가입)</span>
  }
  if (!user.is_active) {
    return <span className="text-xs text-slate-400">비활성 계정</span>
  }

  function close() {
    setIsConfirming(false)
    setError(null)
  }

  return (
    <>
      <span className="flex items-center justify-end gap-2">
        {isSent && <span className="text-xs text-emerald-700">보냈습니다</span>}
        <button
          type="button"
          onClick={() => setIsConfirming(true)}
          className="text-xs font-medium text-brand hover:text-brand-hover"
        >
          {isSent ? '다시 보내기' : '재설정 메일 보내기'}
        </button>
      </span>
      {isConfirming && (
        <ActionConfirmModal
          title="비밀번호 재설정 메일을 보낼까요?"
          description={`${user.email}(으)로 재설정 링크를 보냅니다. 지금 비밀번호는 회원이 링크에서 새로 정할 때까지 그대로입니다.`}
          confirmLabel="보내기"
          error={error}
          isPending={isPending}
          onConfirm={() =>
            mutate(user.id, {
              onSuccess: () => {
                setIsSent(true)
                close()
              },
              onError: (mutationError) =>
                setError(extractErrorMessage(mutationError, '메일을 보내지 못했습니다.')),
            })
          }
          onClose={close}
        />
      )}
    </>
  )
}
