import assert from 'node:assert/strict'
import test from 'node:test'

import { parseThemePref, resolveTheme } from '../app/utils/theme.ts'

test('Сохраняет допустимый выбор темы из cookie', () => {
  assert.equal(parseThemePref('light'), 'light')
  assert.equal(parseThemePref('dark'), 'dark')
  assert.equal(parseThemePref('system'), 'system')
})

test('Выбирает системную тему при неизвестном или отсутствующем значении', () => {
  assert.equal(parseThemePref('evil'), 'system')
  assert.equal(parseThemePref(undefined), 'system')
})

test('Явный выбор темы имеет приоритет над сохранённой темой и подсказкой браузера', () => {
  assert.equal(resolveTheme('dark', {}), 'dark')
  assert.equal(resolveTheme('light', { resolvedCookie: 'dark', hint: 'dark' }), 'light')
})

test('В системном режиме подсказка браузера имеет приоритет над сохранённой темой', () => {
  assert.equal(resolveTheme('system', { resolvedCookie: 'dark' }), 'dark')
  assert.equal(resolveTheme('system', { resolvedCookie: 'light', hint: 'dark' }), 'dark')
  assert.equal(resolveTheme('system', { resolvedCookie: 'light', hint: '"dark"' }), 'dark')
  assert.equal(resolveTheme('system', { resolvedCookie: 'dark', hint: 'light' }), 'light')
  assert.equal(resolveTheme('system', { resolvedCookie: 'dark', hint: 'unknown' }), 'dark')
})

test('В системном режиме учитывает подсказку браузера при недействительной cookie', () => {
  assert.equal(resolveTheme('system', { resolvedCookie: 'x', hint: 'dark' }), 'dark')
})

test('В системном режиме без cookie и подсказки выбирает светлую тему', () => {
  assert.equal(resolveTheme('system', {}), 'light')
})
