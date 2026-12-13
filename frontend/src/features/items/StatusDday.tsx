import type { ItemStatus } from './api'
import { STATUS_DOT_STYLES, STATUS_LABELS } from './constants'
import { formatDday } from './format'

/** 만료노트의 남은 기간 표기: 상태 점 + 상태 이름 + D-day.
 * 목록·상세·일정 어디서든 이 모양 하나로 통일한다. */
export function StatusDday({
  status,
  daysUntilExpiry,
  className = '',
}: {
  status: ItemStatus
  daysUntilExpiry: number
  className?: string
}) {
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 text-xs ${className}`}>
      <span aria-hidden className={`h-1.5 w-1.5 rounded-full ${STATUS_DOT_STYLES[status]}`} />
      {/* 좁은 화면에선 점 색으로만 보이고, 글자는 화면 읽기 프로그램에만 남긴다 */}
      <span className="text-slate-500 max-sm:sr-only">{STATUS_LABELS[status]}</span>
      <span
        className={`w-12 text-right font-medium ${status === 'urgent' ? 'text-red-700' : 'text-slate-900'}`}
      >
        {formatDday(daysUntilExpiry)}
      </span>
    </span>
  )
}
