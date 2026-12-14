import type { BillingCycle, ItemCategory, ItemStatus } from './api'

// 백엔드 ExpiryItem.Category 선택지와 순서/값을 맞춘다 (backend/apps/items/models/expiry_item.py).
export const CATEGORY_OPTIONS: { value: ItemCategory; label: string }[] = [
  { value: 'subscription', label: '구독' },
  { value: 'contract', label: '계약' },
  { value: 'warranty', label: '보증' },
  { value: 'membership', label: '멤버십' },
  { value: 'insurance', label: '보험' },
  { value: 'other', label: '기타' },
]

// status는 백엔드가 계산해서 내려주는 값이라(ExpiryItem.status) 선택지가 아니라
// 표시용 라벨/배지 스타일만 필요하다.
export const STATUS_LABELS: Record<ItemStatus, string> = {
  expired: '만료됨',
  urgent: '임박',
  upcoming: '예정',
  normal: '여유',
}

// 달력 칸처럼 면을 칠해야 하는 곳에서만 쓰는 옅은 배경. 목록에서는 StatusDday(점 + D-day)를 쓴다.
export const STATUS_BADGE_STYLES: Record<ItemStatus, string> = {
  expired: 'bg-slate-100 text-slate-500',
  urgent: 'bg-red-50 text-red-700',
  upcoming: 'bg-amber-50 text-amber-800',
  normal: 'bg-emerald-50 text-emerald-800',
}

// 상태 점. 색은 의미(임박 = 빨강, 예정 = 주황, 여유 = 초록)를 나를 때만 쓴다.
export const STATUS_DOT_STYLES: Record<ItemStatus, string> = {
  expired: 'bg-slate-300',
  urgent: 'bg-red-600',
  upcoming: 'bg-amber-500',
  normal: 'bg-emerald-600',
}

/** 상태 이름. 지난 반복 결제는 끝난 게 아니라 낸 것이라 "만료됨" 대신 "결제됨"으로 보인다. */
export function statusLabel(item: { status: ItemStatus; is_paid: boolean }): string {
  return item.is_paid ? '결제됨' : STATUS_LABELS[item.status]
}

export function categoryLabel(category: ItemCategory): string {
  return CATEGORY_OPTIONS.find((option) => option.value === category)?.label ?? category
}

// 백엔드 ExpiryItem.BillingCycle 선택지와 순서/값을 맞춘다.
export const BILLING_CYCLE_OPTIONS: { value: BillingCycle; label: string }[] = [
  { value: 'one_time', label: '1회성' },
  { value: 'monthly', label: '매월' },
  { value: 'yearly', label: '매년' },
]

export function billingCycleLabel(cycle: BillingCycle): string {
  return BILLING_CYCLE_OPTIONS.find((option) => option.value === cycle)?.label ?? cycle
}

// "알림 시점" 칩 선택지. notify_days_before(0~365)는 임의 값을 허용하지만,
// Figma 디자인은 자주 쓰는 세 값만 칩으로 고른다.
export const NOTIFY_DAYS_PRESETS: { value: number; label: string }[] = [
  { value: 7, label: '7일 전' },
  { value: 3, label: '3일 전' },
  { value: 0, label: '당일' },
]

// 항목 이니셜 아바타. 카테고리마다 색을 다르게 칠하면 목록이 무지개가 되어
// 정작 상태 색(임박/예정)이 묻힌다 — 모두 같은 중립 면을 쓰고 카테고리는 글자로 보여준다.
export const CATEGORY_AVATAR_STYLES: Record<ItemCategory, string> = {
  subscription: 'bg-slate-100 text-slate-600',
  contract: 'bg-slate-100 text-slate-600',
  warranty: 'bg-slate-100 text-slate-600',
  membership: 'bg-slate-100 text-slate-600',
  insurance: 'bg-slate-100 text-slate-600',
  other: 'bg-slate-100 text-slate-600',
}
