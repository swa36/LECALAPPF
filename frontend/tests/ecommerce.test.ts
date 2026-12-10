import assert from 'node:assert/strict'
import test from 'node:test'

import {
  ecommerceEvent, pushEcommerceTo, ymProductFromCartItem, ymProductFromDetail,
} from '../app/utils/ecommerce.ts'

const product = { id: 'LP-1', name: 'Плёнка', price: 1500, quantity: 2, category: 'Капот' }

test('Событие detail, add и remove содержит валюту и товары', () => {
  for (const action of ['detail', 'add', 'remove'] as const) {
    assert.deepEqual(ecommerceEvent(action, [product]), {
      ecommerce: { currencyCode: 'RUB', [action]: { products: [product] } },
    })
  }
})

test('Событие purchase несёт номер заказа и выручку', () => {
  const event = ecommerceEvent('purchase', [product], { id: 'A-10', revenue: 3000 })
  assert.deepEqual(event, {
    ecommerce: {
      currencyCode: 'RUB',
      purchase: { products: [product], actionField: { id: 'A-10', revenue: 3000 } },
    },
  })
})

test('Товар из карточки: артикул, цена и категория', () => {
  const detail = { article: 'LP-1', name: 'Плёнка', price: 1500, category: { name: 'Капот' } }
  assert.deepEqual(ymProductFromDetail(detail), { id: 'LP-1', name: 'Плёнка', price: 1500, quantity: 1, category: 'Капот' })
})

test('Товар из карточки без цены и категории', () => {
  const detail = { article: 'LP-2', name: 'Набор', price: null, category: null }
  assert.deepEqual(ymProductFromDetail(detail), { id: 'LP-2', name: 'Набор', price: 0, quantity: 1, category: undefined })
})

test('Товар из корзины: количество по умолчанию из позиции', () => {
  const item = { article: 'LP-1', name: 'Плёнка', unit_price: 1500, quantity: 3 }
  assert.deepEqual(ymProductFromCartItem(item), { id: 'LP-1', name: 'Плёнка', price: 1500, quantity: 3 })
  assert.equal(ymProductFromCartItem(item, 1).quantity, 1)
})

test('Без номера счётчика dataLayer не трогается', () => {
  const target: { dataLayer?: unknown[] } = {}
  pushEcommerceTo(target, '', ecommerceEvent('add', [product]))
  assert.equal(target.dataLayer, undefined)
})

test('С номером счётчика событие попадает в dataLayer', () => {
  const target: { dataLayer?: unknown[] } = {}
  const event = ecommerceEvent('add', [product])
  pushEcommerceTo(target, '123', event)
  assert.deepEqual(target.dataLayer, [event])
})
