// 카카오 로그인은 JS SDK로 인가 코드(code)만 받고, 그 코드를 access_token
// 으로 교환하는 건 반드시 백엔드에서 한다 — client_secret이 필요할 수
// 있는데 그건 브라우저로 넘기면 안 되는 값이라서다(features/auth/api.ts의
// kakaoLogin 참고).
declare global {
  interface Window {
    Kakao?: {
      init: (jsKey: string) => void
      isInitialized: () => boolean
      Auth: {
        authorize: (options: { redirectUri: string; state?: string }) => void
      }
    }
  }
}

const KAKAO_SDK_SRC = 'https://t1.kakaocdn.net/kakao_js_sdk/2.8.2/kakao.min.js'

let sdkPromise: Promise<void> | null = null

function loadKakaoSdk(): Promise<void> {
  sdkPromise ??= new Promise((resolve, reject) => {
    if (window.Kakao) {
      resolve(undefined)
      return
    }
    const script = document.createElement('script')
    script.src = KAKAO_SDK_SRC
    script.crossOrigin = 'anonymous'
    script.onload = () => resolve(undefined)
    script.onerror = () => reject(new Error('카카오 SDK를 불러오지 못했습니다.'))
    document.head.appendChild(script)
  }).then(() => {
    const jsKey = import.meta.env.VITE_KAKAO_JS_KEY
    if (!jsKey) {
      throw new Error('VITE_KAKAO_JS_KEY가 설정되어 있지 않습니다.')
    }
    if (!window.Kakao?.isInitialized()) {
      window.Kakao?.init(jsKey)
    }
  })
  return sdkPromise
}

export function getKakaoRedirectUri(): string {
  return `${window.location.origin}/auth/kakao/callback`
}

// 로그인 CSRF 방지용 state. 남이 자기 카카오 계정으로 받은 인가 코드를 콜백
// 주소에 넣어 보내면, 그 링크를 연 사람이 남의 계정으로 로그인되고 그 계정에
// 자기 정보를 넣게 된다. 시작할 때 만든 값을 이 탭의 sessionStorage에 두고,
// 콜백에 같은 값이 돌아온 경우에만 코드를 쓴다.
const KAKAO_STATE_KEY = 'kakao_oauth_state'

function createState(): string {
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

export async function startKakaoLogin(): Promise<void> {
  await loadKakaoSdk()
  const state = createState()
  sessionStorage.setItem(KAKAO_STATE_KEY, state)
  // 성공하면 카카오 동의 화면으로 페이지 전체가 리다이렉트되므로 이 함수는
  // 정상적으로는 반환되지 않는다.
  window.Kakao?.Auth.authorize({ redirectUri: getKakaoRedirectUri(), state })
}

/**
 * 콜백으로 돌아온 state가 이 탭에서 시작한 값과 같은지 확인한다.
 * 저장한 값은 한 번만 쓰도록 결과와 상관없이 지운다.
 */
export function consumeKakaoState(returned: string | null): boolean {
  const expected = sessionStorage.getItem(KAKAO_STATE_KEY)
  sessionStorage.removeItem(KAKAO_STATE_KEY)
  return Boolean(expected) && returned === expected
}
