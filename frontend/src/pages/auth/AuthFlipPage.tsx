import { useState } from 'react'
import { useLocation } from 'react-router-dom'
import { AuthLayout, authCardClassName } from '../../components/layout/AuthLayout'
import { LoginForm } from './LoginForm'
import { SignupForm } from './SignupForm'

/**
 * /login과 /signup이 함께 쓰는 화면. 카드 한 장의 앞면이 로그인, 뒷면이 회원가입이고
 * 주소가 바뀌면 카드가 뒤집힌다. 두 주소가 같은 컴포넌트를 렌더하므로 React가
 * 화면을 새로 만들지 않고 그대로 두어서, 뒤집히는 전환이 이어서 재생된다.
 *
 * 두 면은 같은 격자 칸에 겹쳐 놓아 카드 높이가 더 긴 쪽에 맞춰진다.
 * 보이지 않는 면은 inert로 막아 Tab 이동·화면 읽기·자동 완성이 닿지 않게 한다.
 *
 * 화면이 계속 살아 있으므로 폼도 그대로 남는다. 그래서 면이 다시 앞으로 올 때마다 key를 바꿔
 * 새 폼으로 만든다 — 가입 후 다시 회원가입을 열면 이전 이름·이메일·비밀번호가 남아 있거나,
 * 돌아온 로그인 면에 지난 오류 문구가 남는 일을 막는다. 사라지는 면은 돌아가는 동안 그대로 둬서
 * 뒤집히는 도중에 내용이 비어 보이지 않게 한다.
 */
export function AuthFlipPage() {
  const { pathname } = useLocation()
  const isSignup = pathname === '/signup'

  // 주소가 바뀔 때(렌더 중 이전 값과 비교) 앞으로 오는 면의 번호를 올린다.
  const [shownPath, setShownPath] = useState(pathname)
  const [faceKeys, setFaceKeys] = useState({ login: 0, signup: 0 })
  if (shownPath !== pathname) {
    setShownPath(pathname)
    setFaceKeys((keys) => (isSignup ? { ...keys, signup: keys.signup + 1 } : { ...keys, login: keys.login + 1 }))
  }

  return (
    <AuthLayout card={false}>
      <div className="[perspective:1600px]">
        <div className={`auth-flip-card grid ${isSignup ? 'is-flipped' : ''}`}>
          <div className={`auth-flip-face ${authCardClassName}`} inert={isSignup}>
            <LoginForm key={faceKeys.login} />
          </div>
          <div className={`auth-flip-face auth-flip-back ${authCardClassName}`} inert={!isSignup}>
            <SignupForm key={faceKeys.signup} />
          </div>
        </div>
      </div>
    </AuthLayout>
  )
}
