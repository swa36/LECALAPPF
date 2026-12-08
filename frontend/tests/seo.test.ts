import assert from 'node:assert/strict'
import test from 'node:test'

import { pageSeo } from '../app/utils/seo.ts'

const seo = {
  title: 'Лекала для фар AITO M5',
  description: 'Готовые лекала PPF',
  canonical: '/product/aito-m5/',
}
const siteUrl = 'https://lekalappf.ru'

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
