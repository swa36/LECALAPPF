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

test('Страницы 2 и далее получают свои title, description и canonical', () => {
  assert.equal(seoUtils.paginatedSeo(seo, 1), seo)
  assert.deepEqual(seoUtils.paginatedSeo(seo, 3), {
    title: 'Лекала для фар AITO M5 — страница 3',
    description: 'Страница 3. Готовые лекала PPF',
    canonical: '/product/aito-m5/?page=3',
  })
})

test('Canonical и og:url совпадают при адресе сайта с конечным слэшем и без него', () => {
  const expected = {
    title: seo.title,
    description: seo.description,
    canonical: `${siteUrl}${seo.canonical}`,
    robots: 'index, follow',
    ogUrl: `${siteUrl}${seo.canonical}`,
    ogType: 'website',
    ogImage: `${siteUrl}/og-default.jpg`,
    ogImageWidth: 1200,
    ogImageHeight: 630,
    ogImageType: 'image/jpeg',
  }

  assert.deepEqual(pageSeo(seo, siteUrl), expected)
  assert.deepEqual(pageSeo(seo, `${siteUrl}/`), expected)
})

test('Передаёт noindex, follow для закрытой от индексации страницы', () => {
  assert.equal(pageSeo({ ...seo, noindex: true }, siteUrl).robots, 'noindex, follow')
})

test('og:image берётся из seo.image и становится абсолютным', () => {
  const result = pageSeo({ ...seo, image: '/media/og/abc.jpg' }, `${siteUrl}/`)
  assert.equal(result.ogImage, `${siteUrl}/media/og/abc.jpg`)
  assert.equal(result.ogImageWidth, 1200)
  assert.equal(result.ogImageHeight, 630)
  assert.equal(result.ogImageType, 'image/jpeg')
})

test('Без своей картинки og:image — общая картинка сайта', () => {
  assert.equal(pageSeo({ ...seo, image: null }, siteUrl).ogImage, `${siteUrl}${seoUtils.DEFAULT_OG_IMAGE}`)
  assert.equal(pageSeo(seo, siteUrl).ogImage, `${siteUrl}/og-default.jpg`)
})

test('Тип Open Graph по умолчанию website и product по запросу', () => {
  assert.equal(pageSeo(seo, siteUrl).ogType, 'website')
  assert.equal(pageSeo(seo, siteUrl, 'product').ogType, 'product')
})
