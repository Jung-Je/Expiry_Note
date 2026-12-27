import axios from 'axios'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { consumeKakaoState, getKakaoRedirectUri } from '../../features/auth/kakao'
import { useAuth } from '../../features/auth/useAuth'

const STATE_MISMATCH_MESSAGE = '로그인 요청을 확인하지 못했습니다. 로그인 화면에서 다시 시도해주세요.'

export function KakaoCallbackPage() {
  const [searchParams] = useSearchParams()
  const code = searchParams.get('code')
  const kakaoError = searchParams.get('error')
  const { loginWithKakao } = useAuth()
  const navigate = useNavigate()
  const [status, setStatus] = useState<'pending' | 'error'>(code && !kakaoError ? 'pending' : 'error')
  const [errorMessage, setErrorMessage] = useState('카카오 로그인에 실패했습니다.')
  // 인가 코드는 한 번만 쓸 수 있어서, React가 effect를 두 번 실행하더라도
  // (StrictMode 등) 교환 요청은 딱 한 번만 나가야 한다.
  const hasStarted = useRef(false)

  useEffect(() => {
    if (!code || kakaoError || hasStarted.current) {
      return
    }
    hasStarted.current = true
    // 이 탭에서 시작한 로그인이 아니면 코드를 쓰지 않는다(kakao.ts의 state 설명 참고).
    const stateMatches = consumeKakaoState(searchParams.get('state'))
    const login = stateMatches
      ? loginWithKakao(code, getKakaoRedirectUri())
      : Promise.reject(new Error(STATE_MISMATCH_MESSAGE))
    login
      .then(() => navigate('/', { replace: true }))
      .catch((error: unknown) => {
        if (!stateMatches) {
          setErrorMessage(STATE_MISMATCH_MESSAGE)
        }
        // 비활성화된 계정(403)과 인증 안 된 같은 이메일 계정(409)은 안내 문구로 온다.
        // 일반 실패와 구분되도록 서버 문구를 그대로 보여준다.
        const httpStatus = axios.isAxiosError(error) ? error.response?.status : undefined
        if (axios.isAxiosError(error) && (httpStatus === 403 || httpStatus === 409)) {
          const detail: unknown = error.response?.data?.detail
          if (typeof detail === 'string') {
            setErrorMessage(detail)
          }
        }
        setStatus('error')
      })
  }, [code, kakaoError, loginWithKakao, navigate, searchParams])

  if (status === 'error') {
    return (
      <div className="mx-auto flex min-h-screen max-w-sm flex-col justify-center gap-4 px-4 text-center">
        <p className="text-sm text-red-600">{errorMessage}</p>
        <Link className="text-sm font-medium text-brand hover:text-brand-hover" to="/login">
          로그인으로 돌아가기
        </Link>
      </div>
    )
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-sm flex-col justify-center gap-4 px-4 text-center">
      <p className="text-sm text-slate-500">카카오 로그인 처리 중...</p>
    </div>
  )
}
