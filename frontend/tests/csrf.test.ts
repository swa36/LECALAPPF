import assert from 'node:assert/strict'
import test from 'node:test'

import { csrfHeader } from '../app/utils/csrf.ts'

test('Берёт CSRF-токен из cookie Django', () => {
  assert.deepEqual(csrfHeader('a=1; csrftoken=XYZ'), { 'X-CSRFToken': 'XYZ' })
})

test('Пропускает заголовок, если CSRF-cookie отсутствует или пустая', () => {
  assert.deepEqual(csrfHeader(''), {})
  assert.deepEqual(csrfHeader('old_csrftoken=XYZ; csrftoken='), {})
})
