import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { z } from 'zod'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import * as authApi from '../features/auth/api'
import { useAuth } from '../features/auth/useAuth'
import type { PaidPlan, Payment, Plan } from '../features/billing/api'
import {
  useCancelSubscriptionMutation,
  useChangePlanMutation,
  usePaymentsQuery,
  useSubscriptionQuery,
} from '../features/billing/hooks'
import { isBillingOpen } from '../features/billing/launch'
import { isUserCancel, startCardRegistration } from '../features/billing/toss'
import { extractErrorMessage } from '../lib/api'
import type { Inquiry, InquiryCategory } from '../features/support/api'
import { useCreateInquiryMutation, useMyInquiriesQuery } from '../features/support/hooks'
import { setThemePreference, useThemePreference, type ThemePreference } from '../features/theme/theme'

const profileSchema = z.object({
  name: z.string().min(1, '이름을 입력하세요.').max(50),
})
type ProfileFormValues = z.infer<typeof profileSchema>

const passwordSchema = z
  .object({
    current_password: z.string().min(1, '현재 비밀번호를 입력하세요.'),
    new_password: z.string().min(8, '비밀번호는 8자 이상이어야 합니다.'),
    new_password_confirm: z.string(),
  })
  .refine((values) => values.new_password === values.new_password_confirm, {
    message: '비밀번호가 일치하지 않습니다.',
    path: ['new_password_confirm'],
  })
type PasswordFormValues = z.infer<typeof passwordSchema>

const INQUIRY_CATEGORY_OPTIONS: { value: InquiryCategory; label: string }[] = [
  { value: 'general', label: '서비스 이용' },
  { value: 'billing', label: '결제/구독' },
  { value: 'bug', label: '오류 신고' },
  { value: 'feature', label: '기능 제안' },
  { value: 'other', label: '기타' },
]

const inquirySchema = z.object({
  category: z.enum(['general', 'billing', 'bug', 'feature', 'other']),
  title: z.string().min(1, '제목을 입력하세요.').max(100),
  content: z.string().min(1, '문의 내용을 입력하세요.').max(5000, '문의 내용은 5000자까지 입력할 수 있습니다.'),
})
type InquiryFormValues = z.infer<typeof inquirySchema>

const inputStyle =
  'rounded-lg border border-slate-200 px-3.5 py-2.5 text-sm focus:border-brand focus:outline-none'

function ProfileTab() {
  const { user, setUser } = useAuth()
  const [status, setStatus] = useState<'idle' | 'success' | 'error'>('idle')
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ProfileFormValues>({
    resolver: zodResolver(profileSchema),
    values: user ? { name: user.name } : undefined,
  })

  async function onSubmit(values: ProfileFormValues) {
    setStatus('idle')
    try {
      const updated = await authApi.updateProfile(values)
      setUser(updated)
      setStatus('success')
    } catch {
      setStatus('error')
    }
  }

  return (
    <div>
      <h2 className="text-base font-semibold text-slate-900">프로필 설정</h2>

      <div className="mt-5 flex items-center gap-3">
        <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xl font-semibold text-slate-600">
          {user?.name?.charAt(0)}
        </div>
        <p className="text-sm text-slate-500">가입 방식: {user?.signup_source === 'kakao' ? '카카오' : '이메일'}</p>
      </div>

      <form className="mt-6 flex max-w-sm flex-col gap-4" onSubmit={handleSubmit(onSubmit)} noValidate>
        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="name">
            이름
          </label>
          <input id="name" className={inputStyle} {...register('name')} />
          {errors.name && <p className="text-sm text-red-600">{errors.name.message}</p>}
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="email">
            이메일
          </label>
          <input
            id="email"
            // 카카오에서 이메일을 받지 못하면 메일이 가지 않는 가짜 주소로 가입돼서 그 주소는 보여 주지 않는다.
            value={user ? (user.can_receive_email ? user.email : '카카오에서 이메일을 받지 않았어요') : ''}
            disabled
            className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-500"
          />
          {user && !user.is_email_verified && user.can_receive_email && <EmailVerificationNotice />}
        </div>

        {status === 'success' && <p className="text-sm text-emerald-600">저장되었습니다.</p>}
        {status === 'error' && <p className="text-sm text-red-600">저장에 실패했습니다.</p>}

        <button
          type="submit"
          disabled={isSubmitting}
          className="self-start rounded-lg bg-brand px-4 py-2 text-sm font-medium text-on-brand transition-colors hover:bg-brand-hover disabled:opacity-50"
        >
          변경사항 저장
        </button>
      </form>
    </div>
  )
}

/** 이메일 인증을 아직 안 한 회원에게 인증 메일을 다시 받을 수 있게 한다. */
function EmailVerificationNotice() {
  const [status, setStatus] = useState<'idle' | 'sending' | 'sent' | 'error'>('idle')
  const [errorMessage, setErrorMessage] = useState('')

  async function handleResend() {
    setStatus('sending')
    try {
      await authApi.resendVerificationEmail()
      setStatus('sent')
    } catch (caught) {
      setErrorMessage(extractErrorMessage(caught, '메일을 보내지 못했습니다. 잠시 후 다시 시도해주세요.'))
      setStatus('error')
    }
  }

  return (
    <div className="mt-1 text-sm">
      <p className="text-amber-700">
        이메일 인증이 아직 끝나지 않았어요.{' '}
        <button
          type="button"
          onClick={handleResend}
          disabled={status === 'sending'}
          className="font-medium text-brand hover:text-brand-hover disabled:opacity-50"
        >
          {status === 'sent' ? '다시 보내기' : '인증 메일 다시 보내기'}
        </button>
      </p>
      {status === 'sent' && (
        <p className="mt-1 text-emerald-600">인증 메일을 보냈어요. 메일함과 스팸함을 확인해주세요.</p>
      )}
      {status === 'error' && <p className="mt-1 text-red-600">{errorMessage}</p>}
    </div>
  )
}

function SecurityTab() {
  const { user, clearSession } = useAuth()
  const navigate = useNavigate()
  const [status, setStatus] = useState<'idle' | 'success' | 'error'>('idle')
  const [errorMessage, setErrorMessage] = useState('')
  const [isWithdrawing, setIsWithdrawing] = useState(false)
  const [isConfirming, setIsConfirming] = useState(false)
  const [withdrawPassword, setWithdrawPassword] = useState('')
  const [withdrawError, setWithdrawError] = useState<string | null>(null)
  const needsPassword = user?.has_password ?? true
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<PasswordFormValues>({ resolver: zodResolver(passwordSchema) })

  async function onSubmit(values: PasswordFormValues) {
    setStatus('idle')
    try {
      await authApi.changePassword({
        current_password: values.current_password,
        new_password: values.new_password,
      })
      setStatus('success')
      reset()
    } catch (error) {
      setErrorMessage(extractErrorMessage(error, '변경에 실패했습니다. 현재 비밀번호를 확인해주세요.'))
      setStatus('error')
    }
  }

  function closeWithdrawDialog() {
    setIsConfirming(false)
    setWithdrawPassword('')
    setWithdrawError(null)
  }

  async function handleWithdraw() {
    if (needsPassword && !withdrawPassword) {
      setWithdrawError('비밀번호를 입력하세요.')
      return
    }
    setWithdrawError(null)
    setIsWithdrawing(true)
    try {
      await authApi.withdraw(needsPassword ? withdrawPassword : undefined)
      clearSession()
      navigate('/login', { replace: true })
    } catch (error) {
      // 비밀번호가 틀리면 창을 닫지 않고 다시 입력받는다.
      setWithdrawError(extractErrorMessage(error, '탈퇴에 실패했습니다. 잠시 후 다시 시도해주세요.'))
      setIsWithdrawing(false)
    }
  }

  return (
    <div>
      <h2 className="text-base font-semibold text-slate-900">비밀번호 변경</h2>
      <form
        className="mt-5 flex max-w-sm flex-col gap-4"
        onSubmit={handleSubmit(onSubmit)}
        noValidate
      >
        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="current_password">
            현재 비밀번호
          </label>
          <input
            id="current_password"
            type="password"
            autoComplete="current-password"
            className={inputStyle}
            {...register('current_password')}
          />
          {errors.current_password && (
            <p className="text-sm text-red-600">{errors.current_password.message}</p>
          )}
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="new_password">
            새 비밀번호
          </label>
          <input
            id="new_password"
            type="password"
            autoComplete="new-password"
            className={inputStyle}
            {...register('new_password')}
          />
          {errors.new_password && <p className="text-sm text-red-600">{errors.new_password.message}</p>}
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="new_password_confirm">
            새 비밀번호 확인
          </label>
          <input
            id="new_password_confirm"
            type="password"
            autoComplete="new-password"
            className={inputStyle}
            {...register('new_password_confirm')}
          />
          {errors.new_password_confirm && (
            <p className="text-sm text-red-600">{errors.new_password_confirm.message}</p>
          )}
        </div>

        {status === 'success' && (
          <p className="text-sm text-emerald-600">
            비밀번호가 변경되었습니다. 다른 기기는 모두 로그아웃 처리됩니다.
          </p>
        )}
        {status === 'error' && <p className="text-sm text-red-600">{errorMessage}</p>}

        <button
          type="submit"
          disabled={isSubmitting}
          className="self-start rounded-lg bg-brand px-4 py-2 text-sm font-medium text-on-brand transition-colors hover:bg-brand-hover disabled:opacity-50"
        >
          변경
        </button>
      </form>

      <div className="mt-10 border-t border-slate-100 pt-6">
        <h2 className="text-base font-semibold text-red-600">계정 탈퇴</h2>
        <p className="mt-2 max-w-sm text-sm text-slate-500">
          탈퇴하면 등록된 만료 항목과 알림이 모두 삭제되며 복구할 수 없습니다.
        </p>
        <button
          type="button"
          onClick={() => setIsConfirming(true)}
          disabled={isWithdrawing}
          className="mt-4 rounded-lg border border-red-200 px-4 py-2 text-sm font-medium text-red-600 transition-colors hover:bg-red-50 disabled:opacity-50"
        >
          회원 탈퇴
        </button>
      </div>

      {isConfirming && (
        <ConfirmDialog
          title="정말 탈퇴하시겠어요?"
          description="등록된 모든 항목과 알림이 함께 삭제되며 되돌릴 수 없습니다."
          confirmLabel="탈퇴"
          onCancel={closeWithdrawDialog}
          onConfirm={handleWithdraw}
          isConfirming={isWithdrawing}
        >
          {needsPassword && (
            <div className="flex flex-col gap-1">
              <label className="text-sm font-medium text-slate-700" htmlFor="withdraw_password">
                현재 비밀번호
              </label>
              <input
                id="withdraw_password"
                type="password"
                autoComplete="current-password"
                className={inputStyle}
                value={withdrawPassword}
                onChange={(e) => setWithdrawPassword(e.target.value)}
              />
            </div>
          )}
          {withdrawError && <p className="mt-2 text-sm text-red-600">{withdrawError}</p>}
        </ConfirmDialog>
      )}
    </div>
  )
}

const INQUIRY_CATEGORY_LABELS = Object.fromEntries(
  INQUIRY_CATEGORY_OPTIONS.map((option) => [option.value, option.label]),
) as Record<InquiryCategory, string>

function formatInquiryDate(value: string): string {
  return new Date(value).toLocaleDateString('ko-KR', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  })
}

function MyInquiryCard({ inquiry }: { inquiry: Inquiry }) {
  return (
    <li className="rounded-lg border border-slate-100 p-4">
      <div className="flex items-center gap-2">
        <span className="shrink-0 whitespace-nowrap rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
          {INQUIRY_CATEGORY_LABELS[inquiry.category]}
        </span>
        <Link
          to={`/inquiries/${inquiry.id}`}
          className="min-w-0 truncate text-sm font-medium text-slate-900 hover:text-brand"
        >
          {inquiry.title}
        </Link>
        <span
          className={`ml-auto shrink-0 whitespace-nowrap rounded-md px-1.5 py-0.5 text-xs font-medium ${
            inquiry.is_answered ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
          }`}
        >
          {inquiry.is_answered ? '답변완료' : '답변대기'}
        </span>
      </div>
      <p className="mt-2 text-xs text-slate-400">{formatInquiryDate(inquiry.created_at)}</p>
      <p className="mt-2 whitespace-pre-wrap text-sm text-slate-600">{inquiry.content}</p>

      {inquiry.is_answered && (
        <div className="mt-3 rounded-lg bg-brand-light/40 p-3">
          <p className="text-xs font-medium text-brand">답변</p>
          <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{inquiry.reply}</p>
        </div>
      )}
    </li>
  )
}

function MyInquiryList() {
  const { data: inquiries, isLoading } = useMyInquiriesQuery()

  if (isLoading) {
    return <p className="mt-5 text-sm text-slate-500">불러오는 중...</p>
  }
  if (!inquiries || inquiries.length === 0) {
    return null
  }

  return (
    <div className="mt-8 max-w-sm">
      <h3 className="text-sm font-semibold text-slate-900">내 문의 내역</h3>
      <ul className="mt-3 flex flex-col gap-3">
        {inquiries.map((inquiry) => (
          <MyInquiryCard key={inquiry.id} inquiry={inquiry} />
        ))}
      </ul>
    </div>
  )
}

function InquiryTab() {
  const [status, setStatus] = useState<'idle' | 'success' | 'error'>('idle')
  const [errorMessage, setErrorMessage] = useState('')
  const createInquiry = useCreateInquiryMutation()
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<InquiryFormValues>({
    resolver: zodResolver(inquirySchema),
    defaultValues: { category: 'general', title: '', content: '' },
  })

  async function onSubmit(values: InquiryFormValues) {
    setStatus('idle')
    try {
      await createInquiry.mutateAsync(values)
      setStatus('success')
      reset()
    } catch (error) {
      setErrorMessage(extractErrorMessage(error, '문의 접수에 실패했습니다.'))
      setStatus('error')
    }
  }

  return (
    <div>
      <h2 className="text-base font-semibold text-slate-900">도움말 및 문의</h2>
      <p className="mt-2 text-sm text-slate-500">서비스 이용 중 궁금한 점을 남겨주세요.</p>
      <form
        className="mt-5 flex max-w-sm flex-col gap-4"
        onSubmit={handleSubmit(onSubmit)}
        noValidate
      >
        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="inquiry_category">
            문의 유형
          </label>
          <select id="inquiry_category" className={inputStyle} {...register('category')}>
            {INQUIRY_CATEGORY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="inquiry_title">
            제목
          </label>
          <input
            id="inquiry_title"
            placeholder="문의 제목을 입력하세요"
            className={inputStyle}
            {...register('title')}
          />
          {errors.title && <p className="text-sm text-red-600">{errors.title.message}</p>}
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-slate-700" htmlFor="inquiry_content">
            내용
          </label>
          <textarea
            id="inquiry_content"
            rows={4}
            maxLength={5000}
            placeholder="문의 내용을 자세히 입력해 주세요."
            className={inputStyle}
            {...register('content')}
          />
          {errors.content && <p className="text-sm text-red-600">{errors.content.message}</p>}
        </div>

        {status === 'success' && (
          <p className="text-sm text-emerald-600">문의가 접수됐습니다. 빠르게 답변드릴게요.</p>
        )}
        {status === 'error' && <p className="text-sm text-red-600">{errorMessage}</p>}

        <button
          type="submit"
          disabled={isSubmitting}
          className="self-start rounded-lg bg-brand px-4 py-2 text-sm font-medium text-on-brand transition-colors hover:bg-brand-hover disabled:opacity-50"
        >
          문의 보내기
        </button>
      </form>

      <MyInquiryList />
    </div>
  )
}

function PaymentStatusBadge({ status }: { status: Payment['status'] }) {
  if (status === 'succeeded') {
    return <span className="text-emerald-600">결제 완료</span>
  }
  if (status === 'refunded') {
    return <span className="text-slate-500">환불</span>
  }
  return <span className="text-red-600">결제 실패</span>
}

function PaymentHistorySection() {
  const { data: payments, isLoading } = usePaymentsQuery()

  if (isLoading || !payments || payments.length === 0) {
    return null
  }

  return (
    <div className="mt-8">
      <h3 className="text-sm font-semibold text-slate-900">결제 내역</h3>
      <div className="mt-3 overflow-x-auto rounded-lg border border-slate-100">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-100 text-slate-500">
              <th className="px-4 py-2 font-medium">결제일</th>
              <th className="px-4 py-2 font-medium">금액</th>
              <th className="px-4 py-2 font-medium">상태</th>
            </tr>
          </thead>
          <tbody>
            {payments.map((payment) => (
              <tr key={payment.id} className="border-b border-slate-50 last:border-0">
                <td className="px-4 py-2 text-slate-600">
                  {(payment.paid_at ?? payment.created_at).slice(0, 10)}
                </td>
                <td className="px-4 py-2 text-slate-600">{payment.amount.toLocaleString()}원</td>
                <td className="px-4 py-2">
                  <PaymentStatusBadge status={payment.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// 가격/항목 제한은 백엔드 apps/billing/services/subscription.py의
// PLAN_MONTHLY_AMOUNT/PLAN_ITEM_LIMIT과 값을 맞춘 화면용 카피 — 별도
// "플랜 카탈로그" API가 없어서 각자 하드코딩하는 지금 구조에서는 여기가
// 유일한 프론트 쪽 소스다. 값을 바꾸면 반드시 백엔드도 같이 바꿀 것.
const PLAN_CARDS: {
  key: Plan
  name: string
  priceLabel: string
  features: string[]
}[] = [
  { key: 'free', name: '무료', priceLabel: '0원', features: ['항목 최대 5개', '만료 임박 알림', '캘린더/통계 보기'] },
  {
    key: 'basic',
    name: '베이직',
    priceLabel: '월 4,900원',
    features: ['항목 최대 15개', '만료 임박 알림', '캘린더/통계 보기', '월간 결제 · 언제든 해지'],
  },
  {
    key: 'pro',
    name: '프로',
    priceLabel: '월 9,900원',
    features: ['항목 최대 1,000개', '만료 임박 알림', '캘린더/통계 보기', '월간 결제 · 언제든 해지'],
  },
]

function planName(plan: Plan): string {
  return PLAN_CARDS.find((card) => card.key === plan)?.name ?? plan
}

/**
 * 플랜 변경 확인. 올리기는 차액이 바로 결제되고, 내리기는 다음 결제일부터 바뀐다
 * (apps/billing/services/subscription.py의 change_plan).
 */
function PlanChangeDialog({
  plan,
  chargeAmount,
  periodEnd,
  isConfirming,
  onCancel,
  onConfirm,
}: {
  plan: PaidPlan
  chargeAmount: number | undefined
  periodEnd: string | null
  isConfirming: boolean
  onCancel: () => void
  onConfirm: () => void
}) {
  const isUpgrade = chargeAmount !== undefined
  const description = !isUpgrade
    ? `${periodEnd}까지는 지금 플랜을 그대로 쓰고, 그날 결제부터 ${planName(plan)} 요금이 청구됩니다.`
    : chargeAmount > 0
    ? `남은 기간 차액 ${chargeAmount.toLocaleString('ko-KR')}원이 등록된 카드로 바로 결제되고, 지금부터 ${planName(plan)} 플랜을 쓸 수 있습니다. 결제일(${periodEnd})은 그대로입니다.`
    : `지금부터 ${planName(plan)} 플랜을 쓸 수 있고, 오늘 결제부터 ${planName(plan)} 요금이 청구됩니다.`
  return (
    <ConfirmDialog
      title={`${planName(plan)} 플랜으로 바꿀까요?`}
      description={description}
      confirmLabel={isUpgrade && chargeAmount > 0 ? '결제하고 변경' : '변경'}
      isConfirming={isConfirming}
      onCancel={onCancel}
      onConfirm={onConfirm}
    />
  )
}

function PricingTab() {
  const { user } = useAuth()
  const { data: subscription, isLoading } = useSubscriptionQuery()
  const changePlan = useChangePlanMutation()
  const cancelSubscription = useCancelSubscriptionMutation()
  const [isRedirecting, setIsRedirecting] = useState(false)
  const [isConfirmingCancel, setIsConfirmingCancel] = useState(false)
  const [confirmingPlan, setConfirmingPlan] = useState<PaidPlan | null>(null)
  const [error, setError] = useState<string | null>(null)

  const currentPlan = subscription?.plan ?? 'free'
  const isPaid = currentPlan !== 'free'
  const isCanceling = subscription?.status === 'canceled'
  const isAdminGranted = subscription?.is_admin_granted ?? false
  const pendingPlan = subscription?.pending_plan || null

  async function handleSubscribe(plan: PaidPlan) {
    if (!subscription) return
    setError(null)
    setIsRedirecting(true)
    try {
      await startCardRegistration({
        customerKey: subscription.customer_key,
        plan,
        // 카카오 가짜 주소는 토스에 넘기지 않는다(영수증 메일이 갈 곳이 없다).
        customerEmail: user?.can_receive_email ? user.email : undefined,
        customerName: user?.name,
      })
    } catch (caught) {
      setIsRedirecting(false)
      if (isUserCancel(caught)) return
      setError('결제창을 여는 데 실패했습니다. 잠시 후 다시 시도해주세요.')
    }
  }

  async function handleChangePlan(plan: PaidPlan) {
    setConfirmingPlan(null)
    setError(null)
    try {
      await changePlan.mutateAsync(plan)
    } catch (caught) {
      setError(extractErrorMessage(caught, '플랜 변경에 실패했습니다. 잠시 후 다시 시도해주세요.'))
    }
  }

  async function handleCancel() {
    setIsConfirmingCancel(false)
    setError(null)
    try {
      await cancelSubscription.mutateAsync()
    } catch (caught) {
      setError(extractErrorMessage(caught, '해지에 실패했습니다. 잠시 후 다시 시도해주세요.'))
    }
  }

  if (isLoading) {
    return <p className="text-sm text-slate-500">불러오는 중...</p>
  }

  return (
    <div>
      <h2 className="text-base font-semibold text-slate-900">요금제</h2>
      <p className="mt-1 text-sm text-slate-500">사용 규모에 맞는 플랜을 선택하세요.</p>

      {isPaid && (
        <div className="mt-4 rounded-lg bg-brand-light px-4 py-3 text-sm text-brand">
          {isAdminGranted
            ? subscription?.current_period_end
              ? `관리자가 부여한 플랜입니다 — ${subscription.current_period_end}까지 이용할 수 있습니다.`
              : '관리자가 부여한 플랜입니다 — 기간 제한 없이 이용할 수 있습니다.'
            : isCanceling
            ? `해지 예약됨 — ${subscription?.current_period_end}까지 현재 플랜이 유지됩니다.`
            : pendingPlan
            ? `${subscription?.current_period_end} 결제부터 ${planName(pendingPlan)} 플랜으로 바뀝니다.`
            : `다음 결제일: ${subscription?.current_period_end}`}
        </div>
      )}

      {error && <p className="mt-4 text-sm text-red-600">{error}</p>}

      <div className="mt-5 grid gap-4 sm:grid-cols-3">
        {PLAN_CARDS.map((card) => {
          const isCurrent = card.key === currentPlan
          const isDark = card.key !== 'free'
          // card.key(Plan)를 'free' 체크 삼항식 안에서 바로 쓰면, 그 체크가
          // onClick 클로저 안까지는 좁혀지지 않아(TS는 프로퍼티 접근의 타입
          // 좁히기를 함수 경계 너머로 유지하지 않음) PaidPlan을 기대하는
          // handleChangePlan에 Plan을 넘기는 타입 에러가 난다. const 변수는
          // 클로저 너머까지 좁혀지므로, 여기서 한 번 좁혀서 재사용한다.
          const paidKey: PaidPlan | null = card.key === 'free' ? null : card.key

          return (
            <div
              key={card.key}
              className={
                isDark
                  ? `rounded-2xl border bg-panel p-6 ${isCurrent ? 'border-white/40' : 'border-transparent'}`
                  : 'rounded-2xl border border-slate-200 bg-surface p-6'
              }
            >
              <h3 className={`text-base font-semibold ${isDark ? 'text-white' : 'text-slate-900'}`}>
                {card.name}
              </h3>
              <p className={`mt-2 text-2xl font-semibold ${isDark ? 'text-white' : 'text-slate-900'}`}>
                {card.priceLabel}
              </p>
              <ul className={`mt-4 flex flex-col gap-2 text-sm ${isDark ? 'text-white/75' : 'text-slate-600'}`}>
                {card.features.map((feature) => (
                  <li key={feature}>· {feature}</li>
                ))}
              </ul>

              <div className="mt-4">
                {isCurrent ? (
                  isCanceling ? (
                    <p
                      className={`rounded-lg px-3 py-2 text-center text-sm font-medium ${
                        isDark ? 'bg-white/10 text-white/75' : 'bg-slate-100 text-slate-500'
                      }`}
                    >
                      해지 예약됨
                    </p>
                  ) : card.key === 'free' || isAdminGranted ? (
                    // 관리자가 부여한 플랜은 결제 주기가 없어 해지 버튼을 두지 않는다.
                    <p className="rounded-lg bg-brand-light px-3 py-2 text-center text-sm font-medium text-brand">
                      현재 플랜
                    </p>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setIsConfirmingCancel(true)}
                      disabled={cancelSubscription.isPending}
                      className="w-full rounded-lg border border-red-400/40 px-4 py-2 text-sm font-medium text-red-300 transition-colors hover:bg-red-400/10 disabled:opacity-50"
                    >
                      구독 해지
                    </button>
                  )
                ) : paidKey === null ? null : !isPaid ? (
                  isBillingOpen ? (
                    <button
                      type="button"
                      onClick={() => handleSubscribe(paidKey)}
                      disabled={isRedirecting}
                      className="w-full rounded-lg bg-brand px-4 py-2 text-sm font-medium text-on-brand transition-colors hover:bg-brand-hover disabled:opacity-50"
                    >
                      {isRedirecting ? '이동 중...' : '시작하기'}
                    </button>
                  ) : (
                    // 신규 구독을 아직 받지 않는다(features/billing/launch.ts).
                    <button
                      type="button"
                      disabled
                      className="w-full cursor-not-allowed rounded-lg bg-white/10 px-4 py-2 text-sm font-medium text-white/60"
                    >
                      준비 중
                    </button>
                  )
                ) : (
                  !isCanceling &&
                  !isAdminGranted &&
                  (paidKey === pendingPlan ? (
                    // 다시 지금 플랜을 고르면 백엔드가 예약을 취소한다.
                    <button
                      type="button"
                      onClick={() => handleChangePlan(currentPlan)}
                      disabled={changePlan.isPending}
                      className="w-full rounded-lg border border-white/20 px-4 py-2 text-sm font-medium text-white/75 transition-colors hover:bg-white/10 disabled:opacity-50"
                    >
                      변경 예약됨 · 예약 취소
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmingPlan(paidKey)}
                      disabled={changePlan.isPending}
                      className="w-full rounded-lg border border-white/20 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-white/10 disabled:opacity-50"
                    >
                      이 플랜으로 변경
                    </button>
                  ))
                )}
              </div>
            </div>
          )
        })}
      </div>

      <PaymentHistorySection />

      {confirmingPlan && subscription && (
        <PlanChangeDialog
          plan={confirmingPlan}
          chargeAmount={subscription.upgrade_charge_amounts[confirmingPlan]}
          periodEnd={subscription.current_period_end}
          isConfirming={changePlan.isPending}
          onCancel={() => setConfirmingPlan(null)}
          onConfirm={() => handleChangePlan(confirmingPlan)}
        />
      )}

      {isConfirmingCancel && (
        <ConfirmDialog
          title="구독을 해지할까요?"
          description="이번 결제 주기가 끝날 때까지는 현재 플랜이 유지됩니다."
          confirmLabel="해지"
          onCancel={() => setIsConfirmingCancel(false)}
          onConfirm={handleCancel}
        />
      )}
    </div>
  )
}

const THEME_OPTIONS: { value: ThemePreference; label: string; description: string }[] = [
  { value: 'system', label: '시스템 설정 따르기', description: '기기의 라이트·다크 설정에 맞춰 바뀝니다.' },
  { value: 'light', label: '라이트', description: '밝은 바탕에 어두운 글자.' },
  { value: 'dark', label: '다크', description: '어두운 바탕에 밝은 글자. 밤에 보기 편합니다.' },
]

/** 테마 미리보기 그림: 사이드바 띠 + 카드 두 장. system은 반반으로 보여준다. */
function ThemeSwatch({ value }: { value: ThemePreference }) {
  const light = (
    <div className="flex h-full bg-[#f8f7f4]">
      <div className="w-1/4 border-r border-[#e3e0d9] bg-white" />
      <div className="flex flex-1 flex-col gap-1.5 p-2">
        <div className="h-2 w-1/2 rounded-sm bg-[#1f1d1a]" />
        <div className="h-5 rounded border border-[#e3e0d9] bg-white" />
        <div className="h-5 rounded border border-[#e3e0d9] bg-white" />
      </div>
    </div>
  )
  const dark = (
    <div className="flex h-full bg-[#121110]">
      <div className="w-1/4 border-r border-[#2f2c28] bg-[#1b1a17]" />
      <div className="flex flex-1 flex-col gap-1.5 p-2">
        <div className="h-2 w-1/2 rounded-sm bg-[#f1efea]" />
        <div className="h-5 rounded border border-[#2f2c28] bg-[#1b1a17]" />
        <div className="h-5 rounded border border-[#2f2c28] bg-[#1b1a17]" />
      </div>
    </div>
  )
  return (
    <div aria-hidden className="relative h-20 overflow-hidden rounded-lg border border-slate-200">
      {value === 'dark' ? dark : light}
      {value === 'system' && <div className="absolute inset-y-0 right-0 w-1/2 overflow-hidden">{dark}</div>}
    </div>
  )
}

/** 화면 탭: 라이트/다크/시스템 중 고르면 바로 적용되고 이 브라우저에 기억된다. */
function DisplayTab() {
  const preference = useThemePreference()

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-base font-semibold text-slate-900">화면 테마</h2>
        <p className="mt-1 text-sm text-slate-500">고르면 바로 적용되고, 이 브라우저에 저장됩니다.</p>
      </div>
      <fieldset>
        <legend className="sr-only">화면 테마</legend>
        <div className="grid gap-3 sm:grid-cols-3">
          {THEME_OPTIONS.map((option) => {
            const isSelected = preference === option.value
            return (
              <label
                key={option.value}
                className={`flex cursor-pointer flex-col gap-3 rounded-xl border p-3 transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-brand ${
                  isSelected ? 'border-brand bg-brand-light' : 'border-slate-200 hover:border-slate-300'
                }`}
              >
                <input
                  type="radio"
                  name="theme"
                  value={option.value}
                  checked={isSelected}
                  onChange={() => setThemePreference(option.value)}
                  className="sr-only"
                />
                <ThemeSwatch value={option.value} />
                <span>
                  <span className={`block text-sm font-medium ${isSelected ? 'text-brand' : 'text-slate-900'}`}>
                    {option.label}
                  </span>
                  <span className="mt-0.5 block text-xs text-slate-500">{option.description}</span>
                </span>
              </label>
            )
          })}
        </div>
      </fieldset>
    </div>
  )
}

type TabKey = 'profile' | 'display' | 'security' | 'inquiry' | 'pricing'

const TABS: { key: TabKey; label: string }[] = [
  { key: 'profile', label: '프로필' },
  { key: 'display', label: '화면' },
  { key: 'inquiry', label: '문의' },
  { key: 'pricing', label: '요금제' },
  { key: 'security', label: '보안' },
]

function isTabKey(value: string | null): value is TabKey {
  return TABS.some((tab) => tab.key === value)
}

export function SettingsPage() {
  const [searchParams] = useSearchParams()
  const tabParam = searchParams.get('tab')
  const [activeTab, setActiveTab] = useState<TabKey>(isTabKey(tabParam) ? tabParam : 'profile')

  return (
    <div>
      <h1 className="text-2xl font-bold text-slate-900">설정</h1>
      <p className="mt-1 text-sm text-slate-500">프로필, 화면, 문의, 요금제 등 설정을 관리하세요.</p>

      {/* 좁은 화면에서는 탭 메뉴를 위쪽 가로 줄로 올리고, 넓은 화면에서만 왼쪽 세로 메뉴로 둔다. */}
      <div className="mt-6 flex flex-col gap-4 lg:flex-row lg:gap-6">
        <nav className="flex shrink-0 gap-1 overflow-x-auto rounded-2xl border border-slate-200 bg-surface p-2 lg:w-48 lg:flex-col">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className={`shrink-0 whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                activeTab === tab.key
                  ? 'bg-brand-light text-brand'
                  : 'text-slate-600 hover:bg-slate-50'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>

        <div className="min-w-0 flex-1 rounded-2xl border border-slate-200 bg-surface p-4 sm:p-6">
          {activeTab === 'profile' && <ProfileTab />}
          {activeTab === 'display' && <DisplayTab />}
          {activeTab === 'inquiry' && <InquiryTab />}
          {activeTab === 'pricing' && <PricingTab />}
          {activeTab === 'security' && <SecurityTab />}
        </div>
      </div>
    </div>
  )
}
