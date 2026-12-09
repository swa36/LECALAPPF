import assert from 'node:assert/strict'
import test from 'node:test'
import { categorySlugPath } from '../app/utils/categoryPath.ts'
import { searchQueryFromRoute, searchRouteQuery } from '../app/utils/searchQuery.ts'

test('Читает вложенный путь категории без конечного слэша', () => {
  assert.equal(categorySlugPath(['moto', 'bak', '']), 'moto/bak')
  assert.equal(categorySlugPath(['moto']), 'moto')
})

test('Отклоняет пустой путь и некорректные сегменты категории', () => {
  for (const path of [undefined, '', [''], ['moto', '', 'bak'], ['moto/bak'], ['moto', '..']]) {
    assert.equal(categorySlugPath(path), undefined)
  }
})

test('Читает первую строку поиска и номер страницы, игнорируя фильтры каталога', () => {
  assert.deepEqual(searchQueryFromRoute({ q: ['  плёнка фары  ', 'мото'], page: '2', zone: 'fary', ordering: 'price' }), {
    q: 'плёнка фары', page: 2,
  })
  assert.deepEqual(searchQueryFromRoute({ q: '  ', page: 'abc' }), { q: '', page: 1 })
  assert.deepEqual(searchQueryFromRoute({}), { q: '', page: 1 })
})

test('Сохраняет поисковую фразу при смене страницы и опускает номер первой страницы', () => {
  const q = 'пленка фары chery tiggo'
  const query = searchRouteQuery(q, 2)

  assert.deepEqual(query, { q, page: '2' })
  assert.deepEqual(searchQueryFromRoute(query), { q, page: 2 })
  assert.deepEqual(searchRouteQuery(q, 1), { q })
})
