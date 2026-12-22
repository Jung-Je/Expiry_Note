import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { AuthLayout } from '../../components/layout/AuthLayout'
import { verifyEmail, type User } from '../../features/auth/api'
import { useAuth } from '../../features/auth/useAuth'

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams()
  const uid = searchParams.get('uid') ?? ''
  const token = searchParams.get('token') ?? ''
  // uid/token이 없으면 애초에 요청할 게 없으니 렌더링 시점에 바로 error로
  // 시작한다 — effect 안에서 동기적으로 setState하면 안 되므로.
  const [status, setStatus] = useState<'pending' | 'success' | 'error'>(
    uid && token ? 'pending' : 'error',
  )
  const { user, setUser } = useAuth()
  const [verifiedUser, setVerifiedUser] = useState<User | null>(null)

  // 로그인한 채로 링크를 열었으면 저장된 내 정보도 바로 인증 완료로 바꾼다.
  // (다른 계정의 링크였으면 건드리지 않는다.)
  useEffect(() => {
    if (verifiedUser && user && user.id === verifiedUser.id && !user.is_email_verified) {
      setUser(verifiedUser)
    }
  }, [verifiedUser, user, setUser])

  // 토큰은 한 번 쓰면 무효가 된다. 개발 모드(StrictMode)는 effect를 두 번 돌려서, 두 번째
  // 요청이 실패해 성공 화면을 "만료된 링크"로 덮을 수 있다. 그래서 한 번만 보낸다.
  const hasStarted = useRef(false)

  useEffect(() => {
    if (!uid || !token || hasStarted.current) {
      return
    }
    hasStarted.current = true
    verifyEmail({ uid, token })
      .then((verified) => {
        setVerifiedUser(verified)
        setStatus('success')
      })
      .catch(() => setStatus('error'))
  }, [uid, token])

  return (
    <AuthLayout>
      <div className="flex flex-col items-center gap-4 text-center">
        {status === 'pending' && <p className="text-sm text-slate-500">이메일 인증을 확인하는 중...</p>}

        {status === 'success' && (
          <>
            <p className="text-sm text-emerald-600">이메일 인증이 완료되었습니다.</p>
            <Link className="text-sm font-medium text-brand hover:text-brand-hover" to={user ? '/' : '/login'}>
              {user ? '대시보드로 가기' : '로그인하러 가기'}
            </Link>
          </>
        )}

        {status === 'error' && (
          <>
            <p className="text-sm text-red-600">유효하지 않거나 만료된 인증 링크입니다.</p>
            <p className="text-sm text-slate-500">
              {user ? '설정의 프로필에서' : '로그인한 뒤 설정의 프로필에서'} 인증 메일을 다시 받을 수 있어요.
            </p>
            <Link
              className="text-sm font-medium text-brand hover:text-brand-hover"
              to={user ? '/settings?tab=profile' : '/login'}
            >
              {user ? '설정으로 가기' : '로그인으로 돌아가기'}
            </Link>
          </>
        )}
      </div>
    </AuthLayout>
  )
}
