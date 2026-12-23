import assert from 'node:assert/strict'
import test from 'node:test'

import {
  cartChangeEvent, ecommerceEvent, orderSnapshot, pushEcommerceTo, ymProductFromCartItem, ymProductFromDetail,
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

test('Товар из карточки: артикул, цена и раздел каталога', () => {
  const detail = { article: 'LP-1', name: 'Плёнка', price: 1500, analytics_category: 'Лекала/Пороги/AUDI' }
  assert.deepEqual(ymProductFromDetail(detail), {
    id: 'LP-1', name: 'Плёнка', price: 1500, quantity: 1, category: 'Лекала/Пороги/AUDI',
  })
})

test('Товар из карточки без цены и раздела', () => {
  const detail = { article: 'LP-2', name: 'Набор', price: null, analytics_category: '' }
  assert.deepEqual(ymProductFromDetail(detail), { id: 'LP-2', name: 'Набор', price: 0, quantity: 1, category: undefined })
})

test('Товар из корзины: количество по умолчанию из позиции и раздел каталога', () => {
  const item = { article: 'LP-1', name: 'Плёнка', unit_price: 1500, quantity: 3, analytics_category: 'Лекала/Капот' }
  assert.deepEqual(ymProductFromCartItem(item), {
    id: 'LP-1', name: 'Плёнка', price: 1500, quantity: 3, category: 'Лекала/Капот',
  })
  assert.equal(ymProductFromCartItem(item, 1).quantity, 1)
  assert.equal(ymProductFromCartItem({ ...item, analytics_category: '' }).category, undefined)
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

test('Сбой push не выходит наружу: метрика не ломает корзину и заказ', () => {
  const target = { dataLayer: { push() { throw new Error('boom') } } as unknown as unknown[] }
  assert.doesNotThrow(() => pushEcommerceTo(target, '123', ecommerceEvent('add', [product])))
})

const line = (quantity: number) => ({ article: 'LP-1', name: 'Плёнка', unit_price: 1500, quantity, analytics_category: 'Лекала' })

test('Количество выросло: add на разницу', () => {
  assert.deepEqual(cartChangeEvent(line(1), line(4)), {
    action: 'add', product: { id: 'LP-1', name: 'Плёнка', price: 1500, quantity: 3, category: 'Лекала' },
  })
})

test('Количество уменьшилось: remove на разницу', () => {
  const change = cartChangeEvent(line(5), line(2))
  assert.equal(change?.action, 'remove')
  assert.equal(change?.product.quantity, 3)
})

test('Сервер оставил прежнее количество: события нет', () => {
  assert.equal(cartChangeEvent(line(2), line(2)), null)
})

test('Позиция исчезла из корзины: remove на всё её количество', () => {
  const change = cartChangeEvent(line(3), undefined)
  assert.equal(change?.action, 'remove')
  assert.equal(change?.product.quantity, 3)
})

test('Позиции не было до изменения: события нет', () => {
  assert.equal(cartChangeEvent(undefined, line(1)), null)
})

test('Покупка гостя: товары и сумма сохраняются, хотя после заказа корзина обнуляется', () => {
  const cart: { value: { items: Parameters<typeof orderSnapshot>[0], total: number } | null } = {
    value: { items: [{ article: 'LP-1', name: 'Плёнка', unit_price: 1500, quantity: 2, analytics_category: 'Капот' }], total: 3000 },
  }
  const ordered = orderSnapshot(cart.value!.items, cart.value!.total)
  // Гостю создан кабинет: шапка видит смену профиля и сбрасывает корзину.
  cart.value!.items.length = 0
  cart.value = null

  assert.deepEqual(ordered, { products: [product], total: 3000 })
})
