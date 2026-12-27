// Caddyfile.example의 CSP는 index.html의 인라인 테마 스크립트를 해시로 허용한다.
// 스크립트를 고치고 해시를 안 바꾸면 CSP를 켠 순간 테마 스크립트가 막히므로 여기서 잡는다.
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const root = resolve(import.meta.dirname, '..')

describe('CSP inline script hash', () => {
  it('matches the theme script in index.html', () => {
    const html = readFileSync(resolve(root, 'index.html'), 'utf8')
    const script = /<script>([\s\S]*?)<\/script>/.exec(html)?.[1]
    expect(script).toBeDefined()
    const hash = createHash('sha256').update(script ?? '').digest('base64')

    const caddyfile = readFileSync(resolve(root, '..', 'Caddyfile.example'), 'utf8')
    expect(caddyfile).toContain(`'sha256-${hash}'`)
  })
})
