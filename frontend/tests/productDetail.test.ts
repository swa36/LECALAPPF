import assert from 'node:assert/strict'
import test from 'node:test'

import type { components } from '../app/types/api.d.ts'
import { productBreadcrumbs, productPageHead, videoInstructionUrl } from '../app/utils/productDetail.ts'

const siteUrl = 'https://lekalappf.ru/'
const detail: components['schemas']['LinkDetail'] = {
  kind: 'link',
  slug: 'ppf-42',
  path: '/cars/aito/m5/i/ppf-42/',
  name: 'Бронеплёнка для фар AITO M5',
  article: 'PPF-42',
  price: null,
  description: 'Комплект для двух фар',
  production_time: '1–2 рабочих дня',
  images: [
    { url: '/media/aito-m5.webp', alt: 'Фото для AITO M5' },
    { url: '/media/ppf-42.webp', alt: 'Общее фото' },
  ],
  category: null,
  breadcrumbs: [
    { name: 'AITO', path: '/cars/aito/' },
    { name: 'M5', path: '/cars/aito/m5/' },
    { name: 'I 2023-', path: '/cars/aito/m5/i/' },
  ],
  zones: [],
  attributes: [],
  video_url: null,
  vehicles: [],
  vehicle: {
    make: { name: 'AITO', path: '/cars/aito/' },
    model: { name: 'M5', path: '/cars/aito/m5/' },
    generation: { title: 'I 2023-', path: '/cars/aito/m5/i/' },
  },
  seo: {
    title: 'Бронеплёнка для фар AITO M5',
    description: 'Комплект для двух фар',
    canonical: '/cars/aito/m5/i/ppf-42/',
    noindex: false,
  },
}

test('Оставляет поколение ссылкой и завершает крошки текущим товаром', () => {
  assert.deepEqual(productBreadcrumbs(detail).slice(-2), [
    { name: 'I 2023-', path: '/cars/aito/m5/i/' },
    { name: 'Бронеплёнка для фар AITO M5', path: '/cars/aito/m5/i/ppf-42/' },
  ])
})

test('Использует первое фото связки в Open Graph и сохраняет порядок фото в JSON-LD', () => {
  const head = productPageHead(detail, siteUrl)

  assert.deepEqual(head.meta, [
    { property: 'og:image', content: 'https://lekalappf.ru/media/aito-m5.webp' },
  ])
  const documents = head.script.map(script => JSON.parse(script.innerHTML))
  const product = documents.find(document => document['@type'] === 'Product')
  const breadcrumbs = documents.find(document => document['@type'] === 'BreadcrumbList')
  assert.deepEqual(product.image, [
    'https://lekalappf.ru/media/aito-m5.webp',
    'https://lekalappf.ru/media/ppf-42.webp',
  ])
  assert.equal(Object.hasOwn(product, 'offers'), false)
  assert.equal(breadcrumbs.itemListElement.at(-1).item, 'https://lekalappf.ru/cars/aito/m5/i/ppf-42/')
})

test('Пропускает og:image для товара без фотографий', () => {
  assert.deepEqual(productPageHead({ ...detail, images: [] }, siteUrl).meta, [])
})

test('Сохраняет текст описания при безопасной вставке JSON-LD в HTML', () => {
  const description = 'Сравнение: 1 < 2, пример строки </script>'
  const { script } = productPageHead({ ...detail, description }, siteUrl)
  const product = script.find(tag => JSON.parse(tag.innerHTML)['@type'] === 'Product')

  assert.ok(product)
  assert.doesNotMatch(product.innerHTML, /</)
  assert.equal(JSON.parse(product.innerHTML).description, description)
})

test('Даёт ссылку на видео только для абсолютного HTTP или HTTPS URL', () => {
  assert.equal(videoInstructionUrl('https://example.com/film?v=1'), 'https://example.com/film?v=1')
  assert.equal(videoInstructionUrl('http://example.com/film'), 'http://example.com/film')
  assert.equal(videoInstructionUrl(null), undefined)
  assert.equal(videoInstructionUrl('javascript:void(0)'), undefined)
  assert.equal(videoInstructionUrl('/film'), undefined)
})
