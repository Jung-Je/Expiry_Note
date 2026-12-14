import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import { formatAmount } from '../features/items/format'
import { useItemStatsQuery } from '../features/items/hooks'
import { useChartColors } from '../features/theme/chartColors'

// 차트 색은 하나만 강조한다: 이번 달(또는 가장 큰 지출)만 잉크 블루,
// 나머지는 같은 회색 단계. 테마별 값은 features/theme/chartColors.ts에 있다.

function formatMonthLabel(month: string): string {
  const [, monthPart] = month.split('-')
  return `${Number(monthPart)}월`
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-surface p-6">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-4 text-2xl font-semibold leading-none text-slate-900">{value}</p>
    </div>
  )
}

export function StatsPage() {
  const { data: stats, isLoading } = useItemStatsQuery()
  const colors = useChartColors()

  if (isLoading) {
    return <p className="text-sm text-slate-500">불러오는 중...</p>
  }

  if (!stats || stats.total_count === 0) {
    return (
      <div>
        <h1 className="text-2xl font-bold text-slate-900">통계</h1>
        <p className="mt-1 text-sm text-slate-500">
          등록된 항목이 없어 통계를 표시할 수 없습니다.{' '}
          <Link to="/items/new" className="font-medium text-brand hover:text-brand-hover">
            항목을 추가해보세요.
          </Link>
        </p>
      </div>
    )
  }

  const monthlyData = stats.monthly_amounts.map((row, index) => ({
    month: formatMonthLabel(row.month),
    total_amount: row.total_amount,
    isCurrent: index === 0,
  }))

  const categoryBreakdown = [...stats.by_category]
    .filter((row) => row.total_amount > 0)
    .sort((a, b) => b.total_amount - a.total_amount)
  const maxCategoryAmount = Math.max(...categoryBreakdown.map((row) => row.total_amount), 1)

  const thisMonthAmount = stats.monthly_amounts[0]?.total_amount ?? 0
  const nextMonthAmount = stats.monthly_amounts[1]?.total_amount ?? 0
  const expiredCount = stats.by_status.find((row) => row.status === 'expired')?.count ?? 0

  return (
    <div>
      <h1 className="text-2xl font-bold text-slate-900">통계</h1>
      <p className="mt-1 text-sm text-slate-500">고정비와 카테고리별 지출을 확인하세요.</p>

      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        <StatCard label="이번 달 고정비" value={formatAmount(thisMonthAmount)} />
        <StatCard label="다음 달 예정 금액" value={formatAmount(nextMonthAmount)} />
        <StatCard label="만료된 항목" value={`${expiredCount}건`} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="rounded-2xl border border-slate-200 bg-surface p-6">
          <div className="flex items-baseline justify-between gap-3">
            <h2 className="text-base font-semibold text-slate-900">월별 고정비</h2>
            <span className="flex items-center gap-1.5 text-xs text-slate-500">
              <span aria-hidden className="h-2 w-2 rounded-sm bg-brand" />
              이번 달
            </span>
          </div>
          <div className="mt-6 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthlyData} margin={{ top: 8, right: 8, left: 8, bottom: 0 }}>
                <XAxis
                  dataKey="month"
                  tickLine={false}
                  axisLine={{ stroke: colors.grid }}
                  tick={{ fill: colors.axis, fontSize: 12 }}
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  tick={{ fill: colors.axis, fontSize: 12 }}
                  width={48}
                  tickFormatter={(value: number) => `${(value / 10000).toLocaleString('ko-KR')}만`}
                />
                <Tooltip
                  formatter={(value) => formatAmount(Number(value))}
                  cursor={{ fill: colors.cursor }}
                  contentStyle={{
                    borderRadius: 8,
                    borderColor: colors.grid,
                    backgroundColor: colors.tooltipBg,
                    color: colors.tooltipText,
                    fontSize: 13,
                  }}
                />
                <Bar dataKey="total_amount" name="고정비" radius={[4, 4, 0, 0]} maxBarSize={40}>
                  {monthlyData.map((row) => (
                    <Cell key={row.month} fill={row.isCurrent ? colors.ink : colors.neutralBar} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-surface p-6">
          <div className="flex items-baseline justify-between gap-3">
            <h2 className="text-base font-semibold text-slate-900">카테고리별 지출</h2>
            <span className="text-xs text-slate-500">이번 달부터 6개월</span>
          </div>
          {categoryBreakdown.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500">결제 금액이 등록된 항목이 없습니다.</p>
          ) : (
            <ul className="mt-4 flex flex-col gap-4">
              {categoryBreakdown.map((row, index) => (
                <li key={row.category}>
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-slate-700">{row.label}</span>
                    <span className="font-medium text-slate-900">{formatAmount(row.total_amount)}</span>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-sm bg-slate-100">
                    <div
                      className="h-full rounded-sm"
                      style={{
                        width: `${(row.total_amount / maxCategoryAmount) * 100}%`,
                        backgroundColor: index === 0 ? colors.ink : colors.neutralBar,
                      }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  )
}
