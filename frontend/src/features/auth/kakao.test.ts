import { beforeEach, describe, expect, it } from 'vitest'
import { consumeKakaoState } from './kakao'

const KEY = 'kakao_oauth_state'

describe('consumeKakaoState', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  it('accepts the state this tab started with, only once', () => {
    sessionStorage.setItem(KEY, 'abc123')
    expect(consumeKakaoState('abc123')).toBe(true)
    expect(consumeKakaoState('abc123')).toBe(false)
  })

  it('rejects a different state and clears the stored one', () => {
    sessionStorage.setItem(KEY, 'abc123')
    expect(consumeKakaoState('evil')).toBe(false)
    expect(sessionStorage.getItem(KEY)).toBeNull()
  })

  it('rejects when no login was started in this tab', () => {
    expect(consumeKakaoState(null)).toBe(false)
    expect(consumeKakaoState('')).toBe(false)
  })
})
