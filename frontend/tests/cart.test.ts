import assert from 'node:assert/strict'
import test from 'node:test'

import { clampQuantity, formatCartPrice, stepQuantity } from '../app/utils/cart.ts'

test('Ограничивает количество диапазоном от 1 до 99', () => {
  assert.equal(clampQuantity(0), 1)
  assert.equal(clampQuantity(150), 99)
  assert.equal(clampQuantity(1), 1)
  assert.equal(clampQuantity(99), 99)
})

test('Отбрасывает дробную часть и заменяет нечисловое значение единицей', () => {
  assert.equal(clampQuantity(NaN), 1)
  assert.equal(clampQuantity(3.7), 3)
})

test('Отображает копейки в серверной сумме', () => {
  assert.equal(formatCartPrice(1250.5), '1\u00a0250,50\u00a0₽')
})

test('Счётчик: плюс до 99, минус на единице — убрать из корзины (0)', () => {
  assert.equal(stepQuantity(1, 1), 2)
  assert.equal(stepQuantity(99, 1), 99)
  assert.equal(stepQuantity(3, -1), 2)
  assert.equal(stepQuantity(1, -1), 0)
})
