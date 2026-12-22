import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import type { AddressInfo } from 'node:net'
import test from 'node:test'

import * as apiPage from '../app/utils/apiPage.ts'

const { API_RETRY, API_TIMEOUT_MS, apiDataKey, retryDroppedConnection } = apiPage

test('Ключ данных страницы различается для разных адресов API', () => {
  const dostavka = apiDataKey('info-page', '/api/v1/pages/dostavka/')
  const oplata = apiDataKey('info-page', '/api/v1/pages/oplata/')
  assert.notEqual(dostavka, oplata)
})

test('Ключ, уже равный адресу API, не меняется', () => {
  assert.equal(apiDataKey('/api/v1/cars/aito/', '/api/v1/cars/aito/'), '/api/v1/cars/aito/')
})

test('Запросы к API ограничены тайм-аутом: при SSR короче, чем в браузере', () => {
  assert.ok(API_TIMEOUT_MS.server > 0 && API_TIMEOUT_MS.server <= 10_000)
  assert.ok(API_TIMEOUT_MS.client >= API_TIMEOUT_MS.server)
})

test('При SSR запрос к API не повторяется: подвисший Django даёт 503 за один тайм-аут', () => {
  assert.equal(API_RETRY.server, 0)
})

test('При 503 пропускает загрузку меню и категорий', () => {
  assert.equal(apiPage.shouldLoadPageNavigation(503), false)
  assert.equal(apiPage.shouldLoadPageNavigation(404), true)
  assert.equal(apiPage.shouldLoadPageNavigation(410), true)
  assert.equal(apiPage.shouldLoadPageNavigation(undefined), true)
})

test('Обрыв соединения при перезапуске воркера Django: запрос повторяется и страница открывается', async () => {
  let requests = 0
  const server = createServer((request, response) => {
    if (++requests === 1) request.socket.destroy()
    else response.end('ok')
  })
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve))
  const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}/`
  try {
    assert.equal(await retryDroppedConnection(async () => (await fetch(url)).text()), 'ok')
    assert.equal(requests, 2)
  } finally {
    server.close()
  }
})

test('Ответ API с ошибкой и тайм-аут не повторяются', async () => {
  const timeout = Object.assign(new Error('timeout'), { cause: new DOMException('timeout', 'TimeoutError') })
  const aborted = new DOMException('aborted', 'AbortError')
  for (const error of [{ statusCode: 404 }, { response: { status: 503 } }, timeout, aborted]) {
    let calls = 0
    await assert.rejects(retryDroppedConnection(() => {
      calls++
      return Promise.reject(error)
    }), thrown => thrown === error)
    assert.equal(calls, 1)
  }
})

test('Если Django не отвечает совсем, повторы заканчиваются исходной ошибкой', async () => {
  let calls = 0
  await assert.rejects(retryDroppedConnection(() => {
    calls++
    return Promise.reject(new TypeError('fetch failed'))
  }), /fetch failed/)
  assert.equal(calls, 3)
})
