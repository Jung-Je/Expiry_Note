import { api } from '../../lib/api'

export type Plan = 'free' | 'basic' | 'pro'
export type PaidPlan = 'basic' | 'pro'
export type SubscriptionStatus = 'active' | 'canceled'

export interface Subscription {
  plan: Plan
  status: SubscriptionStatus
  customer_key: string
  current_period_end: string | null
  // 관리자가 결제 없이 부여한 플랜. current_period_end는 유지되는 마지막 날
  // (null이면 기간 제한 없음)이고, 직접 변경·해지할 수 없다.
  is_admin_granted: boolean
  // 예약된 다운그레이드. 다음 결제일에 이 플랜으로 바뀐다. ''면 예약 없음.
  pending_plan: PaidPlan | ''
  item_count: number
  item_limit: number | null
  // 지금 이 플랜으로 올리면 바로 청구되는 차액(남은 기간만큼 일할). 결제 중일 때만 있다.
  upgrade_charge_amounts: Partial<Record<PaidPlan, number>>
}

export type PaymentStatus = 'succeeded' | 'failed' | 'refunded'

export interface Payment {
  id: number
  amount: number
  status: PaymentStatus
  order_id: string
  paid_at: string | null
  created_at: string
}

export async function getSubscription(): Promise<Subscription> {
  const { data } = await api.get<Subscription>('/billing/subscription/')
  return data
}

export async function subscribe(authKey: string, plan: PaidPlan): Promise<Subscription> {
  const { data } = await api.post<Subscription>('/billing/subscribe/', {
    auth_key: authKey,
    plan,
  })
  return data
}

export async function changePlan(plan: PaidPlan): Promise<Subscription> {
  const { data } = await api.post<Subscription>('/billing/change-plan/', { plan })
  return data
}

export async function cancelSubscription(): Promise<Subscription> {
  const { data } = await api.post<Subscription>('/billing/cancel/')
  return data
}

export async function listPayments(): Promise<Payment[]> {
  const { data } = await api.get<Payment[]>('/billing/payments/')
  return data
}
