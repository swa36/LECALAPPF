import assert from 'node:assert/strict'
import test from 'node:test'

import { buildRobots, buildSitemapXml } from '../server/utils/sitemap.ts'
import * as sitemap from '../server/utils/sitemap.ts'

const siteUrl = 'https://lekalappf.ru'
const data = {
  categories: ['/catalog/film/'],
  cars: ['/cars/aito/'],
  links: ['/cars/aito/m5/i/film/'],
  products: ['/product/film/'],
  pages: ['/info/about/'],
}

test('Адрес из запроса используется только в режиме разработки', () => {
  const origin = 'http://localhost:3000'
  assert.equal(sitemap.resolveSiteUrl(siteUrl, origin, false), siteUrl)
  assert.equal(sitemap.resolveSiteUrl(siteUrl, origin, true), siteUrl)
  assert.equal(sitemap.resolveSiteUrl('', origin, true), origin)
  assert.equal(sitemap.resolveSiteUrl('', origin, false), null)
  assert.equal(sitemap.resolveSiteUrl('  ', origin, false), null)
})

test('Карта сайта экранирует специальные символы XML в адресах', () => {
  const xml = buildSitemapXml({ ...data, pages: [`/info/?q=a&x=<>'"`] }, siteUrl)

  assert.ok(xml.includes(`<loc>${siteUrl}/info/?q=a&amp;x=&lt;&gt;&apos;&quot;</loc>`))
})

test('Карта сайта сохраняет порядок разделов и удаляет повторы', () => {
  const xml = buildSitemapXml({ ...data, categories: ['/catalog/', ...data.categories], pages: ['/info/about/', '/'] }, siteUrl)
  const paths = ['/', '/cars/', '/catalog/', ...data.categories, ...data.cars, ...data.links, ...data.products, ...data.pages]

  assert.match(xml, /<urlset xmlns="http:\/\/www\.sitemaps\.org\/schemas\/sitemap\/0\.9">/)
  assert.deepEqual(
    Array.from(xml.matchAll(/<loc>(.*?)<\/loc>/g), match => match[1]),
    paths.map(path => siteUrl + path),
  )
})

test('Конечный слэш в адресе сайта не меняет карту сайта и robots.txt', () => {
  assert.equal(buildSitemapXml(data, `${siteUrl}/`), buildSitemapXml(data, siteUrl))
  assert.equal(buildRobots(`${siteUrl}/`), buildRobots(siteUrl))
})

test('robots.txt закрывает поиск и API и указывает абсолютный адрес карты сайта', () => {
  assert.equal(buildRobots(siteUrl).trimEnd(), [
    'User-agent: *',
    'Disallow: /search/',
    'Disallow: /api/',
    `Sitemap: ${siteUrl}/sitemap.xml`,
  ].join('\n'))
})
