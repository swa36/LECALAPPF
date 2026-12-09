import assert from 'node:assert/strict'
import test from 'node:test'

import { API_RETRY, API_TIMEOUT_MS, apiDataKey } from '../app/utils/apiPage.ts'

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
