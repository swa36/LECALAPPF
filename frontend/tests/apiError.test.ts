import assert from 'node:assert/strict'
import test from 'node:test'

import { toPageError } from '../app/utils/apiError.ts'

function fetchError(status: number, data?: { product_path?: string }) {
  return Object.assign(new Error(`Ошибка API ${status}`), {
    name: 'FetchError',
    statusCode: status,
    response: { status },
    data,
  })
}

test('Перенаправляет удалённую связку на общую карточку с 301', () => {
  const path = '/product/aito-m5/'
  const error = toPageError(fetchError(404, { product_path: path }))

  assert.equal(error.statusCode, 301)
  assert.equal(error.redirect, path)
})

test('Возвращает 404 без пути к общей карточке', () => {
  assert.deepEqual(toPageError(fetchError(404)), {
    statusCode: 404,
    message: 'Страница не найдена',
  })
})

test('Возвращает 404 при внешнем пути к карточке', () => {
  assert.deepEqual(toPageError(fetchError(404, { product_path: '//example.com/product/aito-m5/' })), {
    statusCode: 404,
    message: 'Страница не найдена',
  })
})

test('Возвращает 410 для снятого с продажи товара', () => {
  assert.deepEqual(toPageError(fetchError(410)), {
    statusCode: 410,
    message: 'Товар снят с продажи',
  })
})

test('Возвращает 404 для неверного адреса с ответом API 400', () => {
  assert.deepEqual(toPageError(fetchError(400)), {
    statusCode: 404,
    message: 'Страница не найдена',
  })
})

test('Возвращает 503, когда API не ответил или ответил 5xx', () => {
  const expected = { statusCode: 503, message: 'Сайт временно недоступен' }

  assert.deepEqual(toPageError(new Error('ECONNREFUSED')), expected)
  assert.deepEqual(toPageError(fetchError(502)), expected)
})
