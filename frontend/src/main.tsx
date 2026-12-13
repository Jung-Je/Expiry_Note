import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
// 저장된 화면 테마를 적용하고 운영체제 테마 변경을 구독한다(첫 적용은 index.html 인라인 스크립트).
import './features/theme/theme'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
