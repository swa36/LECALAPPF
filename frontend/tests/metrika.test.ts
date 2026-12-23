import assert from 'node:assert/strict'
import test from 'node:test'

import {
  createHitTracker, isSecretUrl, ORDER_GOAL, PAYMENT_GOAL, orderGoalParams, removeHydrationPayload, sanitizeHitUrl, withoutSecretQuery,
} from '../app/utils/metrika.ts'

const TOKEN = '3f2b8c1e-4d5a-4b6c-8d7e-9f0a1b2c3d4e'

test('Ссылки с секретом: оплата, результат заказа со старым token, сброс пароля', () => {
  assert.equal(isSecretUrl(`https://lekalappf.ru/pay/${TOKEN}/`), true)
  assert.equal(isSecretUrl(`/pay/${TOKEN}/`), true)
  assert.equal(isSecretUrl(`/pay/${TOKEN}`), true)
  assert.equal(isSecretUrl(`/checkout/result/?status=fail&number=LP-000123&token=${TOKEN}`), true)
  assert.equal(isSecretUrl('/password-reset/confirm/?uid=MQ&token=abc-123'), true)
  assert.equal(isSecretUrl('/password-reset/confirm/?uid=MQ'), true)
})

test('Обычные страницы секретом не считаются', () => {
  for (const url of [
    'https://lekalappf.ru/',
    '/catalog/?page=2',
    '/checkout/result/?status=invoice&number=LP-000123',
    '/password-reset/confirm/',
    '/product/payment-film/',
    '/pay/',
    '/search/?q=token',
  ]) assert.equal(isSecretUrl(url), false, url)
})

test('Хит: сегмент токена в /pay/ скрыт, параметры token и uid убраны', () => {
  assert.equal(sanitizeHitUrl(`https://lekalappf.ru/pay/${TOKEN}/`), 'https://lekalappf.ru/pay/hidden/')
  assert.equal(sanitizeHitUrl(`https://lekalappf.ru/pay/${TOKEN}`), 'https://lekalappf.ru/pay/hidden')
  assert.equal(
    sanitizeHitUrl(`https://lekalappf.ru/checkout/result/?status=fail&number=LP-000123&token=${TOKEN}`),
    'https://lekalappf.ru/checkout/result/?status=fail&number=LP-000123',
  )
  assert.equal(
    sanitizeHitUrl('https://lekalappf.ru/password-reset/confirm/?uid=MQ&token=abc-123'),
    'https://lekalappf.ru/password-reset/confirm/',
  )
  assert.equal(sanitizeHitUrl(`/pay/${TOKEN}/?token=${TOKEN}`), '/pay/hidden/')
})

test('Хит обычной страницы не меняется', () => {
  for (const url of [
    'https://lekalappf.ru/',
    'https://lekalappf.ru/catalog/plenka/?page=2&sort=price',
    'https://lekalappf.ru/search/?q=%D0%BA%D0%B0%D0%BF%D0%BE%D1%82',
    '/cars/bmw/x5/',
  ]) assert.equal(sanitizeHitUrl(url), url)
})

test('В хит не попадает ни token=, ни токен оплаты', () => {
  for (const url of [
    `https://lekalappf.ru/pay/${TOKEN}/`,
    `https://lekalappf.ru/checkout/result/?token=${TOKEN}&status=paid`,
    'https://lekalappf.ru/password-reset/confirm/?token=abc&uid=MQ',
  ]) {
    const hit = sanitizeHitUrl(url)
    assert.doesNotMatch(hit, /token=|uid=/)
    assert.ok(!hit.includes(TOKEN))
    assert.equal(isSecretUrl(hit), false)
  }
})

function trackerSpy() {
  const calls: unknown[][] = []
  const tracker = createHitTracker({
    init: () => calls.push(['init']),
    hit: (url, options) => calls.push(['hit', url, options]),
    goal: (name, params) => calls.push(['goal', name, params]),
  })
  return { calls, tracker }
}

test('Цель на работающем счётчике уходит сразу (оплата при оформлении заказа)', () => {
  const { calls, tracker } = trackerSpy()
  tracker.track('https://lekalappf.ru/checkout/', 'Оформление')
  tracker.reachGoal(PAYMENT_GOAL, orderGoalParams('LP-000123', 2190))
  assert.deepEqual(calls.at(-1), [
    'goal', 'payment_success', { order_id: 'LP-000123', order_price: 2190, currency: 'RUB' },
  ])
})

test('Цель «заказ создан» несёт номер и сумму и не смешивается с целью оплаты', () => {
  const { calls, tracker } = trackerSpy()
  tracker.track('https://lekalappf.ru/cart/', 'Корзина')
  tracker.reachGoal(ORDER_GOAL, orderGoalParams('LP-000123', 2190))
  assert.deepEqual(calls.at(-1), [
    'goal', 'order_created', { order_id: 'LP-000123', order_price: 2190, currency: 'RUB' },
  ])
  assert.notEqual(ORDER_GOAL, PAYMENT_GOAL)
})

test('Оплата по ссылке: цель ждёт счётчик и уходит один раз после хита страницы без токена', () => {
  const { calls, tracker } = trackerSpy()
  tracker.track(`https://lekalappf.ru/pay/${TOKEN}/`, 'Оплата заказа')
  tracker.reachGoal(PAYMENT_GOAL, orderGoalParams('LP-000123', 990))
  assert.deepEqual(calls, [])

  tracker.track('https://lekalappf.ru/checkout/result/?status=paid&number=LP-000123', 'Спасибо, заказ оплачен')
  assert.deepEqual(calls.map(call => call[0]), ['init', 'hit', 'goal'])
  assert.deepEqual(calls[1], ['hit', 'https://lekalappf.ru/checkout/result/?status=paid&number=LP-000123', {
    title: 'Спасибо, заказ оплачен', referer: 'https://lekalappf.ru/pay/hidden/',
  }])

  tracker.track('https://lekalappf.ru/catalog/', 'Каталог')
  assert.equal(calls.filter(call => call[0] === 'goal').length, 1)
})

test('Холодный заход на чистую страницу: init, затем хит с заголовком', () => {
  const { calls, tracker } = trackerSpy()
  tracker.track('https://lekalappf.ru/catalog/', 'Каталог')
  assert.deepEqual(calls, [['init'], ['hit', 'https://lekalappf.ru/catalog/', { title: 'Каталог' }]])
  assert.equal(tracker.initialised, true)
})

test('Повтор того же адреса хит не отправляет', () => {
  const { calls, tracker } = trackerSpy()
  tracker.track('https://lekalappf.ru/catalog/', 'Каталог')
  tracker.track('https://lekalappf.ru/catalog/', 'Каталог')
  assert.equal(calls.filter(call => call[0] === 'hit').length, 1)
})

test('Следующий хит передаёт предыдущий адрес как referer', () => {
  const { calls, tracker } = trackerSpy()
  tracker.track('https://lekalappf.ru/', 'Главная')
  tracker.track('https://lekalappf.ru/cart/', 'Корзина')
  assert.deepEqual(calls.at(-1), ['hit', 'https://lekalappf.ru/cart/', { title: 'Корзина', referer: 'https://lekalappf.ru/' }])
})

test('На адресе с секретом счётчик не подключается, пока не будет чистой страницы', () => {
  const { calls, tracker } = trackerSpy()
  tracker.track(`https://lekalappf.ru/pay/${TOKEN}/`, 'Оплата заказа')
  tracker.track('https://lekalappf.ru/password-reset/confirm/?uid=MQ&token=abc', 'Новый пароль')
  assert.deepEqual(calls, [])
  assert.equal(tracker.initialised, false)

  tracker.track('https://lekalappf.ru/catalog/', 'Каталог')
  assert.deepEqual(calls, [
    ['init'],
    ['hit', 'https://lekalappf.ru/catalog/', { title: 'Каталог', referer: 'https://lekalappf.ru/password-reset/confirm/' }],
  ])
})

test('Если счётчик уже работает, адрес с секретом уходит в хит только очищенным', () => {
  const { calls, tracker } = trackerSpy()
  tracker.track('https://lekalappf.ru/', 'Главная')
  tracker.track(`https://lekalappf.ru/pay/${TOKEN}/`, 'Оплата заказа')
  assert.deepEqual(calls.at(-1), ['hit', 'https://lekalappf.ru/pay/hidden/', { title: 'Оплата заказа', referer: 'https://lekalappf.ru/' }])
  assert.ok(!JSON.stringify(calls).includes(TOKEN))
})

test('Из запроса страницы убираются только token, uid и cart', () => {
  assert.deepEqual(
    withoutSecretQuery({ status: 'fail', number: 'LP-000123', token: TOKEN }),
    { status: 'fail', number: 'LP-000123' },
  )
  assert.deepEqual(withoutSecretQuery({ uid: 'MQ', token: 'abc' }), {})
  assert.deepEqual(withoutSecretQuery({ uid: 'MQ', token: 'abc', cart: 'c0ffee', next: '/cart/' }), { next: '/cart/' })
  assert.equal(withoutSecretQuery({ status: 'paid' }), null)
})

test('Данные гидратации (с токеном из адреса и заказа) убираются со страницы перед запуском счётчика', () => {
  const removed: string[] = []
  const element = (id: string) => ({ remove: () => removed.push(id) })
  const doc = { getElementById: (id: string) => (id === '__NUXT_DATA__' ? element(id) : null) }

  removeHydrationPayload(doc)
  assert.deepEqual(removed, ['__NUXT_DATA__'])

  // Повторный вызов и страница без данных — без ошибок.
  assert.doesNotThrow(() => removeHydrationPayload({ getElementById: () => null }))
})
