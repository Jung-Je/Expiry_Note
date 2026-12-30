import {
  eachDayOfInterval,
  endOfMonth,
  endOfWeek,
  format,
  isSameMonth,
  isToday,
  startOfMonth,
  startOfWeek,
} from 'date-fns'
import { Link } from 'react-router-dom'
import { AlertIcon, ArrowRightIcon, PlusIcon } from '../components/icons'
import { formatAmount } from '../features/items/format'
import { useItemsQuery, useItemStatsQuery, useMonthlyCalendarQuery } from '../features/items/hooks'
import { ItemListRow } from '../features/items/ItemListRow'

const WEEKDAY_LABELS = ['일', '월', '화', '수', '목', '금', '토']

/** 숫자 하나짜리 요약 카드: 라벨, 큰 숫자, 설명 한 줄. 누르면 그 숫자를 이루는 목록으로 간다. */
function StatCard({
  label,
  value,
  caption,
  to,
  tone = 'default',
}: {
  label: string
  value: string
  caption: string
  /** 이 숫자를 이루는 항목들을 보여주는 목록 화면 경로. */
  to: string
  tone?: 'default' | 'alert'
}) {
  return (
    <Link
      to={to}
      className="group flex flex-col rounded-2xl border border-slate-200 bg-surface p-6 transition-colors hover:border-slate-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
    >
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-500">{label}</p>
        <ArrowRightIcon
          width={16}
          height={16}
          className="text-slate-300 transition-[color,transform] group-hover:translate-x-0.5 group-hover:text-slate-500"
        />
      </div>
      <p
        className={`mt-auto pt-6 text-3xl font-semibold leading-none ${tone === 'alert' ? 'text-red-700' : 'text-slate-900'}`}
      >
        {value}
      </p>
      <p className="mt-2 text-xs text-slate-500">{caption}</p>
    </Link>
  )
}

/** 이번 달 예정 금액은 영수증 한 장으로 보여준다 — 이 화면에서 유일하게 공들인 물건. */
function MonthReceipt({ amount, isLoading }: { amount: number | null; isLoading: boolean }) {
  const today = new Date()
  return (
    <Link
      to={`/items?month=${format(today, 'yyyy-MM')}`}
      className="group block h-full drop-shadow-[0_1px_1px_rgba(31,29,26,0.10)] transition-[filter] hover:drop-shadow-[0_4px_8px_rgba(31,29,26,0.10)] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-brand"
    >
      <div className="receipt-edge flex h-full flex-col bg-surface px-6 pb-8 pt-6">
        <div className="flex items-center justify-between text-sm">
          <p className="text-slate-500">이번 달 예정 금액</p>
          <p className="text-slate-400">{format(today, 'yyyy.MM')}</p>
        </div>
        <p className="mt-auto pt-6 text-4xl font-semibold leading-none tracking-tight text-brand">
          {isLoading ? '-' : formatAmount(amount)}
        </p>
        <div className="mt-6 flex items-center justify-between border-t border-dashed border-slate-300 pt-3 text-xs text-slate-500">
          <span>{format(today, 'M')}월 결제·만료 합계</span>
          <span className="flex items-center gap-1 transition-colors group-hover:text-slate-900">
            내역 보기
            <ArrowRightIcon width={14} height={14} />
          </span>
        </div>
      </div>
    </Link>
  )
}

function MiniCalendar() {
  const today = new Date()
  const year = today.getFullYear()
  const month = today.getMonth() + 1
  const { data: calendar } = useMonthlyCalendarQuery(year, month)

  const datesWithItems = new Set((calendar?.days ?? []).filter((day) => day.items.length > 0).map((day) => day.date))

  const gridStart = startOfWeek(startOfMonth(today))
  const gridEnd = endOfWeek(endOfMonth(today))
  const gridDays = eachDayOfInterval({ start: gridStart, end: gridEnd })

  return (
    <div className="rounded-2xl border border-slate-200 bg-surface p-6">
      <h2 className="text-base font-semibold text-slate-900">
        {year}년 {month}월
      </h2>
      <div className="mt-4 grid grid-cols-7 gap-y-1.5 text-center text-xs">
        {WEEKDAY_LABELS.map((label) => (
          <div key={label} className="text-slate-400">
            {label}
          </div>
        ))}
        {gridDays.map((day) => {
          const key = format(day, 'yyyy-MM-dd')
          const inCurrentMonth = isSameMonth(day, today)
          const hasItems = datesWithItems.has(key)

          return (
            <div key={key} className="flex flex-col items-center gap-0.5 py-0.5">
              <span
                className={
                  isToday(day)
                    ? 'flex h-6 w-6 items-center justify-center rounded-full bg-brand font-medium text-on-brand'
                    : inCurrentMonth
                      ? 'flex h-6 w-6 items-center justify-center text-slate-700'
                      : 'flex h-6 w-6 items-center justify-center text-slate-300'
              }
              >
                {day.getDate()}
              </span>
              <span className={`h-1 w-1 rounded-full ${hasItems ? 'bg-brand' : ''}`} />
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function DashboardPage() {
  const { data: stats, isLoading: isStatsLoading } = useItemStatsQuery()
  const { data: urgentItems, isLoading: isUrgentLoading } = useItemsQuery({ status: 'urgent' })

  const thisMonthAmount = stats?.monthly_amounts[0]?.total_amount ?? null
  const urgentCount = stats?.by_status.find((row) => row.status === 'urgent')?.count ?? 0
  const mostUrgentItem = urgentItems?.[0]

  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">대시보드</h1>
          <p className="mt-1 text-sm text-slate-500">
            다가오는 결제와 만료 일정을 확인하세요.
          </p>
        </div>
        <Link
          to="/items/new"
          className="flex h-10 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg bg-brand px-4 text-sm font-medium text-on-brand transition-[background-color,transform] hover:bg-brand-hover active:scale-[0.98]"
        >
          <PlusIcon width={16} height={16} />
          새 항목 추가
        </Link>
      </div>

      <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr]">
        <div className="sm:col-span-2 lg:col-span-1">
          <MonthReceipt amount={thisMonthAmount} isLoading={isStatsLoading} />
        </div>
        <StatCard
          label="7일 이내 만료"
          value={isStatsLoading ? '-' : `${urgentCount}건`}
          caption="지금 확인이 필요한 항목"
          to="/items?status=urgent"
          tone={urgentCount > 0 ? 'alert' : 'default'}
        />
        <StatCard
          label="등록한 항목"
          value={isStatsLoading ? '-' : `${stats?.total_count ?? 0}건`}
          caption="지금까지 등록한 전체 항목"
          to="/items"
        />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="rounded-2xl border border-slate-200 bg-surface p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">다가오는 일정</h2>
            <Link
              to="/schedule"
              className="flex items-center gap-1 text-sm text-slate-500 transition-colors hover:text-slate-900"
            >
              전체 보기
              <ArrowRightIcon width={14} height={14} />
            </Link>
          </div>

          {isUrgentLoading ? (
            <p className="mt-3 text-sm text-slate-500">불러오는 중...</p>
          ) : urgentItems && urgentItems.length > 0 ? (
            <ul className="mt-3 flex flex-col divide-y divide-slate-100">
              {urgentItems.map((item) => (
                <li key={`${item.id}-${item.expiry_date}`}>
                  <ItemListRow item={item} />
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-slate-500">7일 이내에 만료되는 항목이 없습니다.</p>
          )}
        </div>

        <div className="flex flex-col gap-6">
          <MiniCalendar />

          {mostUrgentItem && (
            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-6">
              <div className="flex items-center gap-1.5 text-sm font-semibold text-amber-800">
                <AlertIcon width={16} height={16} />
                이번 달 확인할 항목
              </div>
              <p className="mt-2 text-sm text-amber-700">
                {mostUrgentItem.title} 일정이{' '}
                {mostUrgentItem.days_until_expiry === 0 ? '오늘이에요.' : `${mostUrgentItem.days_until_expiry}일 남았어요.`}
              </p>
              <Link
                to={`/items/${mostUrgentItem.id}`}
                className="mt-3 inline-block text-sm font-medium text-amber-800 underline underline-offset-4"
              >
                지금 확인하기
              </Link>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
