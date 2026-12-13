import { useSyncExternalStore } from 'react'

/**
 * 화면 테마(라이트/다크). 사용자가 고른 값은 이 브라우저의 localStorage에 둔다 —
 * 계정이 아니라 기기 취향이라 서버에 저장하지 않는다.
 *
 * 'system'이면 운영체제 설정(prefers-color-scheme)을 따르고, 운영체제 설정이 바뀌면 바로 따라간다.
 * 실제 색 전환은 <html data-theme="dark">에서 index.css의 색 변수를 바꾸는 방식이다.
 * index.html의 인라인 스크립트가 React보다 먼저 같은 규칙으로 data-theme을 붙여서
 * 다크 모드 사용자가 첫 화면에서 흰 화면이 번쩍이는 일을 막는다(두 곳의 키·규칙을 같이 고칠 것).
 */
export type ThemePreference = 'system' | 'light' | 'dark'
export type ResolvedTheme = 'light' | 'dark'

export const THEME_STORAGE_KEY = 'expiry-note:theme'

const darkQuery = typeof window !== 'undefined' ? window.matchMedia('(prefers-color-scheme: dark)') : null

function readPreference(): ThemePreference {
  try {
    const value = localStorage.getItem(THEME_STORAGE_KEY)
    return value === 'light' || value === 'dark' ? value : 'system'
  } catch {
    return 'system'
  }
}

export function resolveTheme(preference: ThemePreference): ResolvedTheme {
  if (preference !== 'system') return preference
  return darkQuery?.matches ? 'dark' : 'light'
}

let preference: ThemePreference = readPreference()
const listeners = new Set<() => void>()

function applyTheme() {
  const resolved = resolveTheme(preference)
  document.documentElement.dataset.theme = resolved
  document.documentElement.style.colorScheme = resolved
  listeners.forEach((listener) => listener())
}

darkQuery?.addEventListener('change', () => {
  if (preference === 'system') applyTheme()
})

export function setThemePreference(next: ThemePreference) {
  preference = next
  try {
    if (next === 'system') localStorage.removeItem(THEME_STORAGE_KEY)
    else localStorage.setItem(THEME_STORAGE_KEY, next)
  } catch {
    // 저장소를 못 쓰는 환경이면 이번 방문 동안만 유지된다.
  }
  applyTheme()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function useThemePreference(): ThemePreference {
  return useSyncExternalStore(subscribe, () => preference)
}

export function useResolvedTheme(): ResolvedTheme {
  return useSyncExternalStore(subscribe, () => resolveTheme(preference))
}

// 모듈을 처음 불러올 때 한 번 적용해 둔다(인라인 스크립트가 막혔을 때의 대비).
if (typeof document !== 'undefined') applyTheme()
