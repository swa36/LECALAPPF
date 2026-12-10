import assert from 'node:assert/strict'
import test from 'node:test'

import { trailingSlashRedirect } from '../server/utils/trailingSlash.ts'

test('Страница без слеша на конце уходит на адрес со слешем', () => {
  assert.equal(trailingSlashRedirect('/cart', ''), '/cart/')
  assert.equal(trailingSlashRedirect('/cars/bmw/x5', ''), '/cars/bmw/x5/')
  assert.equal(trailingSlashRedirect('/product/plenka-na-kapot', ''), '/product/plenka-na-kapot/')
  assert.equal(trailingSlashRedirect('/catalog/%D0%BF%D0%BB%D1%91%D0%BD%D0%BA%D0%B0', ''), '/catalog/%D0%BF%D0%BB%D1%91%D0%BD%D0%BA%D0%B0/')
})

test('Запрос сохраняется при редиректе', () => {
  assert.equal(trailingSlashRedirect('/catalog', '?page=2&sort=price'), '/catalog/?page=2&sort=price')
  assert.equal(trailingSlashRedirect('/search', 'q=капот'), '/search/?q=капот')
  assert.equal(trailingSlashRedirect('/cart', '?'), '/cart/')
})

test('Адрес со слешем и главная не трогаются', () => {
  assert.equal(trailingSlashRedirect('/', ''), null)
  assert.equal(trailingSlashRedirect('/cart/', ''), null)
  assert.equal(trailingSlashRedirect('/catalog/', '?page=2'), null)
})

test('Служебные пути и файлы не трогаются', () => {
  for (const path of [
    '/api/v1/pages/home', '/api', '/media/og/abc.jpg', '/media',
    '/_nuxt/entry.js', '/_nuxt', '/__nuxt_error', '/__nuxt_island/x',
    '/robots.txt', '/sitemap.xml', '/og-default.jpg', '/favicon.ico', '/brand/logo.svg',
  ]) assert.equal(trailingSlashRedirect(path, ''), null, path)
})

test('Адрес, похожий на чужой домен, не превращается в открытый редирект', () => {
  assert.equal(trailingSlashRedirect('//evil.example', ''), null)
  assert.equal(trailingSlashRedirect('/\\evil.example', ''), null)
  assert.equal(trailingSlashRedirect('evil', ''), null)
})
