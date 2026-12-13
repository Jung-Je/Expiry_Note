import { useEffect, useState, type ReactNode } from 'react'

// 인증 화면끼리 오갈 때마다 달력과 카드가 다시 등장하면 거슬리므로,
// 등장 애니메이션은 탭을 연 뒤 처음 한 번만 재생한다.
let hasPlayedIntro = false

function usePlayIntroOnce() {
  const [playIntro] = useState(() => !hasPlayedIntro)
  useEffect(() => {
    hasPlayedIntro = true
  }, [])
  return playIntro
}

/** 탁상 달력 한 장. 만료노트가 하는 일(결제일 며칠 전에 알려주기)을 장식 없이 보여준다.
 * 이미지가 아니라 코드로 그려서 글꼴·색 토큰을 그대로 따른다. */
function DeskCalendarPage({ playIntro }: { playIntro: boolean }) {
  return (
    <div
      className={`w-64 -rotate-2 rounded-2xl border border-slate-200 bg-surface text-slate-900 shadow-[0_16px_32px_rgba(31,29,26,0.10)] ${
        playIntro ? 'auth-calendar-enter' : ''
      }`}
    >
      <div className="flex h-11 items-center justify-between rounded-t-2xl bg-brand px-5 text-sm font-medium text-on-brand">
        <span>12월</span>
        <span className="flex gap-10" aria-hidden>
          <span className="h-2 w-2 rounded-full bg-panel" />
          <span className="h-2 w-2 rounded-full bg-panel" />
        </span>
        <span>화요일</span>
      </div>
      <div className="relative [perspective:800px]">
        <div className="flex flex-col items-center px-5 pb-6 pt-5">
          <span className="text-7xl font-semibold leading-none tracking-tight">24</span>
          <span className="mt-3 text-sm font-medium text-brand">결제 3일 전</span>
        </div>
        {/* 어제 날짜 한 장이 위로 넘어가며 떨어져 나가고 오늘(결제 3일 전)이 드러난다 —
            하루씩 줄어드는 남은 날짜를 한 번에 보여주는 장면. */}
        {playIntro && (
          <div
            aria-hidden
            className="auth-calendar-sheet absolute inset-0 flex flex-col items-center bg-surface px-5 pb-6 pt-5"
          >
            <span className="text-7xl font-semibold leading-none tracking-tight">23</span>
            <span className="mt-3 text-sm font-medium text-slate-500">결제 4일 전</span>
          </div>
        )}
      </div>
      <div className="flex items-center justify-between border-t border-dashed border-slate-300 px-5 py-4 text-sm">
        <span className="text-slate-500">영상 구독 · 매월</span>
        <span className="font-medium">13,500원</span>
      </div>
    </div>
  )
}

/** 인증 화면 한 장에 쓰는 흰 카드. 로그인/회원가입은 카드 두 장을 앞뒤로 붙여 뒤집는다. */
// 좁은 화면은 바탕 자체가 흰색이라 카드 여백·그림자 없이 바로 내용을 놓는다.
export const authCardClassName =
  'rounded-2xl bg-surface lg:border lg:border-slate-200 lg:p-8 lg:shadow-[0_16px_32px_rgba(31,29,26,0.08)]'

/**
 * 인증 화면 공통 틀. 화면 전체를 앱과 같은 따뜻한 밝은 회색으로 깔고 가운데에 [달력 · 소개]와
 * [카드]를 나란히 모은다. 예전엔 먹색 배경이었는데, 넓은 어두운 바탕 위 흰 글자는 난시가 있으면
 * 번져 보이고 흰 카드와 밝기 차이도 커서 눈이 쉽게 피로해 밝은 바탕으로 바꿨다.
 * 회색 위 글자는 모두 4.5:1 이상 대비가 나오도록 slate-600 이상만 쓴다.
 * 예전엔 왼쪽 패널과 오른쪽 흰 영역이 화면을 반씩 차지해 빈 공간이 컸다.
 * 좁은 화면에선 달력을 빼고 카드만 흰 바탕에 꽉 채운다.
 *
 * card=false면 children을 카드로 감싸지 않는다(카드를 직접 그리는 뒤집기 화면용).
 */
export function AuthLayout({ children, card = true }: { children: ReactNode; card?: boolean }) {
  const playIntro = usePlayIntroOnce()

  return (
    <div className="flex min-h-screen items-center justify-center bg-surface lg:bg-slate-100 dark:lg:bg-slate-50">
      <div className="flex w-full max-w-5xl items-center justify-center gap-20 px-4 py-10 lg:px-10">
        <div className="hidden w-80 shrink-0 flex-col gap-12 text-slate-900 lg:flex">
          <div className="flex items-baseline gap-2">
            <p className="text-base font-semibold">만료노트</p>
            <p className="text-xs text-slate-600">Before Pay</p>
          </div>
          <DeskCalendarPage playIntro={playIntro} />
          <div>
            <h2 className="text-3xl font-bold leading-snug tracking-tight">
              결제 전에,
              <br />
              만료되기 전에
            </h2>
            <p className="mt-4 text-sm text-slate-600">
              구독과 계약 일정을 한곳에서 관리하고 놓치기 전에 알림을 받아보세요.
            </p>
          </div>
        </div>

        <div className={`w-full max-w-[420px] ${playIntro ? 'auth-card-enter' : ''}`}>
          <p className="mb-6 text-base font-semibold text-slate-900 lg:hidden">만료노트</p>
          {card ? <div className={authCardClassName}>{children}</div> : children}
        </div>
      </div>
    </div>
  )
}
