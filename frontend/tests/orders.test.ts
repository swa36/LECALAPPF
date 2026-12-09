import assert from 'node:assert/strict'
import test from 'node:test'
import { canPayByCard, orderStatusLabel, paymentMethodLabel } from '../app/utils/orders.ts'

test('статус заказа: неоплаченный счёт ждёт оплаты по счёту, карта — онлайн', () => {
  assert.equal(orderStatusLabel('new', 'invoice'), 'Ожидает оплаты по счёту')
  assert.equal(orderStatusLabel('new', 'card'), 'Ожидает оплаты')
  assert.equal(orderStatusLabel('paid', 'card'), 'Оплачен')
  assert.equal(orderStatusLabel('canceled', 'invoice'), 'Отменён')
})

test('способ оплаты: подписи для кабинета', () => {
  assert.equal(paymentMethodLabel('card'), 'Картой онлайн')
  assert.equal(paymentMethodLabel('invoice'), 'По счёту')
})

test('оплатить картой можно только новый заказ с оплатой картой', () => {
  assert.equal(canPayByCard({ status: 'new', payment_method: 'card' }), true)
  assert.equal(canPayByCard({ status: 'paid', payment_method: 'card' }), false)
  assert.equal(canPayByCard({ status: 'new', payment_method: 'invoice' }), false)
})
