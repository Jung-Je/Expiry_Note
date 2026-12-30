// zod는 빠른 검증 코드를 만들 수 있는지 `new Function`으로 한 번 떠본다. CSP가 eval을 막으므로
// 그때마다 콘솔에 위반이 찍혀 진짜 위반을 가린다. 폼 검증에는 빠른 경로가 필요 없어 끈다.
// 스키마를 만들기 전에 적용돼야 해서 main.tsx가 App보다 먼저 불러온다.
import { z } from 'zod'

z.config({ jitless: true })
