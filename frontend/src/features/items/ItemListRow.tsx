import { Link } from 'react-router-dom'
import type { ExpiryItem } from './api'
import { CATEGORY_AVATAR_STYLES, categoryLabel } from './constants'
import { formatAmount } from './format'
import { StatusDday } from './StatusDday'

/** 항목 한 줄(아바타 · 이름 · 유형/날짜 · 금액 · 상태). 누르면 상세로 간다.
 * 대시보드 "다가오는 일정"과 항목 목록 화면이 같은 모양을 쓰도록 공유한다.
 * 금액과 D-day는 줄마다 같은 열에 오도록 폭을 고정한다. */
export function ItemListRow({ item }: { item: ExpiryItem }) {
  return (
    <Link
      to={`/items/${item.id}`}
      className="-mx-2 flex items-center gap-3 rounded-lg px-2 py-3 transition-colors hover:bg-slate-50"
    >
      <span
        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-sm font-medium ${CATEGORY_AVATAR_STYLES[item.category]}`}
      >
        {item.title.charAt(0)}
      </span>
      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-2 text-sm font-medium text-slate-900">
          <span className="truncate">{item.title}</span>
          {item.is_cancelled && <span className="shrink-0 text-xs font-normal text-emerald-700">해지 완료</span>}
        </p>
        <p className="mt-0.5 truncate text-xs text-slate-500">
          {categoryLabel(item.category)} · {item.expiry_date}
        </p>
      </div>
      <span className="shrink-0 text-right text-sm text-slate-700 sm:w-24">
        {formatAmount(item.amount)}
      </span>
      <StatusDday status={item.status} isPaid={item.is_paid} daysUntilExpiry={item.days_until_expiry} />
    </Link>
  )
}
