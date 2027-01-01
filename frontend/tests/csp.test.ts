import assert from 'node:assert/strict'
import test from 'node:test'

import { addScriptNonce, cspHeaderName, cspPolicy, cspReportLines } from '../server/utils/csp.ts'

test('nonce ставится во все теги script без своего nonce', () => {
  const html = '<script>window.__NUXT__={}</script><script type="module" src="/_nuxt/a.js" crossorigin></script>'
    + '<script nonce="old">x</script><scripts></scripts>'
  assert.equal(
    addScriptNonce(html, 'abc'),
    '<script nonce="abc">window.__NUXT__={}</script><script nonce="abc" type="module" src="/_nuxt/a.js" crossorigin></script>'
    + '<script nonce="old">x</script><scripts></scripts>',
  )
})

test('Политика: nonce в script-src, без unsafe-inline для скриптов, нужные внешние источники', () => {
  const policy = cspPolicy('n0nce')
  const directive = (name: string) => policy.split('; ').find((part) => part.startsWith(`${name} `)) ?? ''
  assert.match(directive('script-src'), /'nonce-n0nce'/)
  assert.doesNotMatch(directive('script-src'), /unsafe-inline|unsafe-eval|strict-dynamic/)
  for (const host of ['https://mc.yandex.ru', 'https://mc.yandex.com', 'https://api-maps.yandex.ru', 'https://widget.cloudpayments.ru']) {
    assert.ok(directive('script-src').includes(host), host)
  }
  for (const host of ['https://mc.yandex.ru', 'https://mc.yandex.com', 'wss://mc.yandex.ru', 'wss://mc.yandex.com']) {
    assert.ok(directive('connect-src').includes(host), host)
  }
  for (const host of ['https://rutube.ru', 'https://vkvideo.ru', 'https://www.youtube-nocookie.com', 'https://widget.cloudpayments.ru']) {
    assert.ok(directive('frame-src').includes(host), host)
  }
  assert.ok(directive('frame-ancestors').includes("'self'"))
  for (const host of ['https://metrika.yandex.ru', 'https://webvisor.com', 'https://*.webvisor.com']) {
    assert.ok(directive('frame-ancestors').includes(host), host)
  }
  assert.equal(directive('object-src'), "object-src 'none'")
  assert.equal(directive('report-uri'), 'report-uri /csp-report/')
})

test('Строгий режим только по явному enforce', () => {
  assert.equal(cspHeaderName(undefined), 'Content-Security-Policy-Report-Only')
  assert.equal(cspHeaderName('report'), 'Content-Security-Policy-Report-Only')
  assert.equal(cspHeaderName('enforce'), 'Content-Security-Policy')
})

test('Отчёт в журнал: без запроса и токена оплаты, оба формата браузеров', () => {
  const token = '3f2b8c1e-1234-4abc-9def-0123456789ab'
  const legacy = cspReportLines({ 'csp-report': {
    'document-uri': `https://lekalappf.ru/pay/${token}/?utm=1`,
    'effective-directive': 'script-src-elem',
    'blocked-uri': 'https://evil.example/x.js?secret=1',
    'source-file': 'https://lekalappf.ru/_nuxt/a.js',
    'line-number': 12,
  } })
  assert.deepEqual(legacy, ['CSP enforce script-src-elem blocked=https://evil.example page=https://lekalappf.ru/pay/:token/ source=https://lekalappf.ru/_nuxt/a.js:12'])

  const modern = cspReportLines([
    { type: 'csp-violation', body: { documentURL: 'https://lekalappf.ru/password-reset/confirm/?uid=1&token=t',
      effectiveDirective: 'script-src-elem', blockedURL: 'inline', disposition: 'report' } },
    { type: 'deprecation', body: {} },
  ])
  assert.deepEqual(modern, ['CSP report script-src-elem blocked=inline page=https://lekalappf.ru/password-reset/confirm/ source=-:'])
  assert.deepEqual(cspReportLines('мусор'), [])
  assert.deepEqual(cspReportLines(null), [])
})
