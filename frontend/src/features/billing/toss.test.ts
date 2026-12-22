import { describe, expect, it } from 'vitest'
import { isUserCancel } from './toss'

describe('isUserCancel', () => {
  it('회원이 카드 등록 창을 닫은 경우만 취소로 본다', () => {
    // 토스 SDK가 창을 닫을 때 실제로 던지는 값(2026-12 확인).
    expect(isUserCancel(Object.assign(new Error('취소되었습니다.'), { code: 'USER_CANCEL' }))).toBe(true)
  })

  it('다른 오류는 실패로 보여준다', () => {
    expect(isUserCancel(Object.assign(new Error('x'), { code: 'INVALID_CARD' }))).toBe(false)
    expect(isUserCancel(new Error('VITE_TOSS_CLIENT_KEY가 설정되어 있지 않습니다.'))).toBe(false)
    expect(isUserCancel(null)).toBe(false)
    expect(isUserCancel('USER_CANCEL')).toBe(false)
  })
})
