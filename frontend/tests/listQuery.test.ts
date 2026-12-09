import assert from 'node:assert/strict'
import test from 'node:test'
import { listApiParams, listQueryFromRoute, routeQueryFor } from '../app/utils/listQuery.ts'

const defaults = { ordering: 'name', page: 1 }

test('Подставляет порядок сортировки и страницу по умолчанию', () => {
  assert.deepEqual(listQueryFromRoute({}), defaults)
  assert.deepEqual(listQueryFromRoute({ page: 'abc', ordering: 'drop' }), defaults)
})

test('Читает страницу, сортировку и зону из адреса', () => {
  assert.deepEqual(listQueryFromRoute({ page: '2', ordering: '-price', zone: 'fary' }), {
    page: 2,
    ordering: '-price',
    zone: 'fary',
  })
})

test('Исключает некорректные зоны и номера страниц', () => {
  for (const zone of ['', '<script>', 'fary/hood', 'fary\n']) {
    assert.deepEqual(listQueryFromRoute({ zone }), defaults)
  }
  for (const page of ['0', '-2', '1.5', '2e1', '0x10', '9007199254740992']) {
    assert.deepEqual(listQueryFromRoute({ page }), defaults)
  }
})

test('Берёт только первое значение повторяющегося параметра', () => {
  assert.deepEqual(listQueryFromRoute({ page: ['3', '4'] }), { ordering: 'name', page: 3 })
  assert.deepEqual(listQueryFromRoute({
    page: [null, '4'],
    ordering: ['price', 'drop'],
    zone: ['fary', 'hood'],
  }), { ordering: 'price', page: 1, zone: 'fary' })
})

test('Убирает из запроса к API значения по умолчанию и отсутствующие параметры', () => {
  assert.deepEqual(listApiParams({ make: 'aito', model: undefined }, {
    ordering: 'name',
    page: 1,
  }), { make: 'aito' })
})

test('Сохраняет выбранные фильтры, сортировку и страницу в адресе и запросе к API', () => {
  const query = { ordering: 'price', page: 2, zone: 'fary' } as const
  const routeQuery = { ordering: 'price', page: '2', zone: 'fary' }

  assert.deepEqual(routeQueryFor(query), routeQuery)
  assert.deepEqual(routeQueryFor({ ordering: 'name', page: 1 }), {})
  assert.deepEqual(listQueryFromRoute(routeQuery), query)
  assert.deepEqual(listApiParams({ make: 'aito', model: 'm5', generation: 'i' }, query), {
    make: 'aito',
    model: 'm5',
    generation: 'i',
    ...routeQuery,
  })
})
