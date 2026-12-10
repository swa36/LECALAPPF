import assert from 'node:assert/strict'
import test from 'node:test'
import type { components } from '../app/types/api.d.ts'
import * as catalogMenu from '../app/utils/catalogMenu.ts'

const { filterMakes } = catalogMenu

const makes: components['schemas']['MakeList'][] = [
  { name: 'Mazda', slug: 'mazda', path: '/cars/mazda/', logo: null, photo: null, count: 12, aliases: [] },
  { name: 'AITO', slug: 'aito', path: '/cars/aito/', logo: null, photo: null, count: 8, aliases: [] },
  { name: 'Jaguar', slug: 'jaguar', path: '/cars/jaguar/', logo: null, photo: null, count: 4, aliases: [] },
  { name: 'Alfa Romeo', slug: 'alfa-romeo', path: '/cars/alfa-romeo/', logo: null, photo: null, count: 3, aliases: [] },
  { name: 'Елка', slug: 'elka', path: '/cars/elka/', logo: null, photo: null, count: 1, aliases: [] },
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

test('Находит марки по началу русского алиаса', () => {
  const toyota = { name: 'Toyota', slug: 'toyota', path: '/cars/toyota/', logo: null, photo: null, count: 2, aliases: ['тойота'] }
  const mercedes = {
    name: 'Mercedes-Benz', slug: 'mercedes-benz', path: '/cars/mercedes-benz/',
    logo: null, photo: null, count: 3, aliases: ['мерседес', 'мерс'],
  }
  assert.deepEqual(filterMakes([toyota, mercedes], '  ТОЙО '), [toyota])
  assert.deepEqual(filterMakes([toyota, mercedes], 'мерс'), [mercedes])
})

test('Пустой поиск сохраняет последнюю показанную марку в панели моделей', () => {
  const selected = catalogMenu.selectCatalogMake(makes, 'jaguar')
  assert.equal(selected, makes[2])
  assert.equal(catalogMenu.selectCatalogMake(filterMakes(makes, 'zxc'), null, selected), selected)
  assert.equal(catalogMenu.selectCatalogMake(filterMakes(makes, 'alfa'), null, selected), makes[3])
  assert.equal(catalogMenu.selectCatalogMake([], null), undefined)
})
