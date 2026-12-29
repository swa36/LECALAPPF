import assert from 'node:assert/strict'
import test from 'node:test'

import { buildRobots, buildSitemapXml } from '../server/utils/sitemap.ts'
import * as sitemap from '../server/utils/sitemap.ts'

const siteUrl = 'https://lekalappf.ru'
const data = {
  categories: ['/catalog/film/'],
  cars: [{ path: '/cars/aito/', lastmod: '2026-12-01' }],
  links: [{ path: '/cars/aito/m5/i/film/', lastmod: null }],
  products: ['/product/film/'],
  pages: [{ path: '/info/about/', lastmod: null }],
  articles: [{ path: '/blog/', lastmod: '2026-12-24' }],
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
  const xml = buildSitemapXml({ ...data, pages: [{ path: `/info/?q=a&x=<>'"`, lastmod: null }] }, siteUrl)

  assert.ok(xml.includes(`<loc>${siteUrl}/info/?q=a&amp;x=&lt;&gt;&apos;&quot;</loc>`))
})

test('Карта сайта сохраняет порядок разделов и удаляет повторы', () => {
  const xml = buildSitemapXml({ ...data, categories: ['/catalog/', ...data.categories], pages: [{ path: '/info/about/', lastmod: null }, { path: '/', lastmod: null }] }, siteUrl)
  const paths = ['/', '/cars/', '/catalog/', ...data.categories, '/cars/aito/', '/cars/aito/m5/i/film/', ...data.products, '/info/about/', '/blog/']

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

test('Карта сайта выводит lastmod только когда дата известна', () => {
  const xml = buildSitemapXml(data, siteUrl)

  assert.ok(xml.includes(`<url><loc>${siteUrl}/cars/aito/</loc><lastmod>2026-12-01</lastmod></url>`))
  assert.ok(xml.includes(`<url><loc>${siteUrl}/cars/aito/m5/i/film/</loc></url>`))
  assert.ok(xml.includes(`<url><loc>${siteUrl}/</loc></url>`))
})

test('При повторе пути выбирается запись с lastmod, а из двух дат — более поздняя', () => {
  const xml = buildSitemapXml({
    ...data,
    cars: [{ path: '/cars/aito/', lastmod: '2026-12-01' }, { path: '/cars/aito/', lastmod: '2026-12-05' }],
    links: [{ path: '/cars/aito/', lastmod: null }],
    pages: [{ path: '/info/x/', lastmod: null }, { path: '/info/x/', lastmod: '2026-11-01' }],
  }, siteUrl)

  assert.equal(xml.match(/\/cars\/aito\/<\/loc>/g)?.length, 1)
  assert.ok(xml.includes(`${siteUrl}/cars/aito/</loc><lastmod>2026-12-05</lastmod>`))
  assert.ok(xml.includes(`${siteUrl}/info/x/</loc><lastmod>2026-11-01</lastmod>`))
})

const bots = [
  'AhrefsBot', 'SemrushBot', 'DotBot', 'MJ12bot', 'DataForSeoBot',
  'SERankingBacklinksBot', 'keys-so-bot', 'PetalBot', 'Bytespider',
  'meta-externalagent', 'meta-webindexer', 'Baiduspider', 'ElevenlabsCrawler', 'Reflectionbot', 'SashaLabBot',
  'VelenPublicWebCrawler', 'ShapBot', 'CogBot',
]
const closed = ['/api/', '/search/', '/cart/', '/checkout/', '/pay/', '/account/', '/login/', '/register/', '/password-reset/', '/blog/editor/']

const yandexCleanParams = 'utm_source&utm_medium&utm_campaign&utm_content&utm_term&yclid&ysclid&ymclid&gclid&fbclid&_openstat&etext&ordering&zone&PAGEN_1&PAGEN_2&sort&order&display&linerow'

test('robots.txt закрывает ботов, служебные разделы, Clean-param для Яндекса и указывает абсолютный адрес карты сайта последней строкой', () => {
  assert.equal(buildRobots(siteUrl).trimEnd(), [
    ...bots.map(bot => `User-agent: ${bot}`),
    'Disallow: /',
    '',
    'User-agent: Yandex',
    ...closed.map(path => `Disallow: ${path}`),
    `Clean-param: ${yandexCleanParams} /`,
    '',
    'User-agent: *',
    ...closed.map(path => `Disallow: ${path}`),
    '',
    `Sitemap: ${siteUrl}/sitemap.xml`,
  ].join('\n'))
})
