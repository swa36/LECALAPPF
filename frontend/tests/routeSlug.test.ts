import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

test('Пропускает только одиночные slug из разрешённых символов', async () => {
  const { slugSegment } = await import('../app/utils/routeSlug.ts')
  const runtime = globalThis as typeof globalThis & { createError?: (options: object) => Error }
  const original = runtime.createError
  runtime.createError = options => Object.assign(new Error(), options)
  try {
    for (const slug of ['..', '.', 'a/b', '%2e', '', 'a\n', '_a', ['aito'], undefined]) {
      assert.throws(() => slugSegment(slug), { statusCode: 404, fatal: true })
    }
    for (const slug of ['aito-m5', 'i_2', 'AITO', '0']) {
      assert.equal(slugSegment(slug), slug)
    }
  } finally {
    if (original) runtime.createError = original
    else delete runtime.createError
  }
})

test('Служебная страница home перенаправляет на главную с 301', () => {
  const page = readFileSync(new URL('../app/pages/info/[slug].vue', import.meta.url), 'utf8')
  assert.match(page, /middleware:[\s\S]*?params\.slug === 'home'[\s\S]*?navigateTo\('\/',\s*\{[^}]*redirectCode:\s*301/)
})
