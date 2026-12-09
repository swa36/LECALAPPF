import assert from 'node:assert/strict'
import test from 'node:test'
import type { components } from '../app/types/api.d.ts'
import { filterMakes } from '../app/utils/catalogMenu.ts'

const makes: components['schemas']['MakeList'][] = [
  { name: 'Mazda', slug: 'mazda', path: '/cars/mazda/', logo: null, count: 12 },
  { name: 'AITO', slug: 'aito', path: '/cars/aito/', logo: null, count: 8 },
  { name: 'Jaguar', slug: 'jaguar', path: '/cars/jaguar/', logo: null, count: 4 },
  { name: 'Alfa Romeo', slug: 'alfa-romeo', path: '/cars/alfa-romeo/', logo: null, count: 3 },
  { name: 'Елка', slug: 'elka', path: '/cars/elka/', logo: null, count: 1 },
]

test('Возвращает все марки в исходном порядке при пустом запросе', () => {
  assert.deepEqual(filterMakes(makes, ''), makes)
})

test('Ищет без учёта регистра и крайних пробелов', () => {
  assert.deepEqual(filterMakes(makes, '  ai '), [makes[1]])
})

test('Считает буквы «ё» и «е» равнозначными', () => {
  assert.deepEqual(filterMakes(makes, 'ЁЛКА'), [makes[4]])
})

test('Ставит совпадения с началом названия первыми и сохраняет порядок в обеих группах', () => {
  assert.deepEqual(filterMakes(makes, 'a'), [makes[1], makes[3], makes[0], makes[2], makes[4]])
  assert.equal(makes[0]?.name, 'Mazda')
})

test('Находит марку по slug', () => {
  assert.deepEqual(filterMakes(makes, 'alfa-romeo'), [makes[3]])
})
