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
 */
export function AuthFlipPage() {
  const { pathname } = useLocation()
  const isSignup = pathname === '/signup'

  return (
    <AuthLayout card={false}>
      <div className="[perspective:1600px]">
        <div className={`auth-flip-card grid ${isSignup ? 'is-flipped' : ''}`}>
          <div className={`auth-flip-face ${authCardClassName}`} inert={isSignup}>
            <LoginForm />
          </div>
          <div className={`auth-flip-face auth-flip-back ${authCardClassName}`} inert={!isSignup}>
            <SignupForm />
          </div>
        </div>
      </div>
    </AuthLayout>
  )
}
