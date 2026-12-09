import assert from 'node:assert/strict'
import test from 'node:test'

import * as seoUtils from '../app/utils/seo.ts'

const { pageSeo } = seoUtils

const seo = {
  title: 'Лекала для фар AITO M5',
  description: 'Готовые лекала PPF',
  canonical: '/product/aito-m5/',
}
const siteUrl = 'https://lekalappf.ru'

test('Canonical страницы 2 и далее включает только номер страницы', () => {
  const path = '/cars/aito/m5/i/'
  assert.equal(seoUtils.paginatedCanonical(path, 1), path)
  assert.equal(seoUtils.paginatedCanonical(path, 2), `${path}?page=2`)
  assert.equal(seoUtils.paginatedCanonical(`${path}?zone=fary&ordering=price`, 3), `${path}?page=3`)
})

test('Canonical и og:url совпадают при адресе сайта с конечным слэшем и без него', () => {
  const expected = {
    title: seo.title,
    description: seo.description,
    canonical: `${siteUrl}${seo.canonical}`,
    robots: 'index, follow',
    ogUrl: `${siteUrl}${seo.canonical}`,
  }

  assert.deepEqual(pageSeo(seo, siteUrl), expected)
  assert.deepEqual(pageSeo(seo, `${siteUrl}/`), expected)
})

test('Передаёт noindex, follow для закрытой от индексации страницы', () => {
  assert.equal(pageSeo({ ...seo, noindex: true }, siteUrl).robots, 'noindex, follow')
})
