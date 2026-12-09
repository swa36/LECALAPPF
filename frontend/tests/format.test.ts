import assert from 'node:assert/strict'
import test from 'node:test'

import { formatPrice, formatProductionTime } from '../app/utils/format.ts'

test('Разделяет разряды и знак рубля неразрывными пробелами', () => {
  assert.equal(formatPrice(2490), '2\u00a0490\u00a0₽')
  assert.equal(formatPrice(1400), '1\u00a0400\u00a0₽')
  assert.equal(formatPrice(990), '990\u00a0₽')
})

test('Показывает «Цена по запросу», если цены нет', () => {
  assert.equal(formatPrice(null), 'Цена по запросу')
})

test('Округляет дробную цену до целого рубля', () => {
  assert.equal(formatPrice(1499.5), '1\u00a0500\u00a0₽')
})

test('Наличие: показывает текст из настроек как есть, пустое — «В наличии»', () => {
  assert.equal(formatProductionTime('В наличии'), 'В наличии')
  assert.equal(formatProductionTime('  В наличии  '), 'В наличии')
  assert.equal(formatProductionTime(''), 'В наличии')
  assert.equal(formatProductionTime('  '), 'В наличии')
  assert.equal(formatProductionTime('2–3 рабочих дня'), '2–3 рабочих дня')
})
