import type { ReactNode } from 'react'

/** 왼쪽 패널의 탁상 달력 한 장. 만료노트가 하는 일(결제일 며칠 전에 알려주기)을
 * 장식 없이 그대로 보여준다. 이미지가 아니라 코드로 그려서 글꼴·색 토큰을 그대로 따른다. */
function DeskCalendarPage() {
  return (
    <div className="w-64 -rotate-2 rounded-2xl bg-white text-slate-900 shadow-[0_24px_48px_rgba(0,0,0,0.35)]">
      <div className="flex h-11 items-center justify-between rounded-t-2xl bg-brand px-5 text-sm font-medium text-white">
        <span>12월</span>
        <span className="flex gap-10" aria-hidden>
          <span className="h-2 w-2 rounded-full bg-sidebar" />
          <span className="h-2 w-2 rounded-full bg-sidebar" />
        </span>
        <span>화요일</span>
      </div>
      <div className="flex flex-col items-center px-5 pb-6 pt-5">
        <span className="text-7xl font-semibold leading-none tracking-tight">24</span>
        <span className="mt-3 text-sm font-medium text-brand">결제 3일 전</span>
      </div>
      <div className="flex items-center justify-between border-t border-dashed border-slate-300 px-5 py-4 text-sm">
        <span className="text-slate-500">영상 구독 · 매월</span>
        <span className="font-medium">13,500원</span>
      </div>
    </div>
  )
}

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen">
      <div className="hidden w-[42%] flex-col justify-between bg-sidebar p-12 text-white lg:flex">
        <div className="flex items-baseline gap-2">
          <p className="text-base font-semibold">만료노트</p>
          <p className="text-xs text-slate-500">Before Pay</p>
        </div>

        <div className="flex justify-center py-12">
          <DeskCalendarPage />
        </div>

        <div>
          <h2 className="text-3xl font-bold leading-snug tracking-tight">
            결제 전에,
            <br />
            만료되기 전에
          </h2>
          <p className="mt-4 max-w-sm text-sm text-slate-400">
            구독과 계약 일정을 한곳에서 관리하고 놓치기 전에 알림을 받아보세요.
          </p>
        </div>
      </div>

      <div className="flex flex-1 items-center justify-center bg-white px-4 py-12">
        <div className="w-full max-w-sm">{children}</div>
      </div>
    </div>
  )
}
