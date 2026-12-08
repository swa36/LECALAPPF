import assert from 'node:assert/strict'
import test from 'node:test'

import type { components } from '../app/types/api.d.ts'
import { breadcrumbJsonLd, productJsonLd } from '../app/utils/jsonld.ts'

const siteUrl = 'https://lekalappf.ru/'
const product: components['schemas']['ProductDetail'] = {
  kind: 'product',
  slug: 'aito-m5',
  path: '/product/aito-m5/',
  name: 'Лекала для фар AITO M5',
  article: 'PPF-42',
  price: 2490,
  description: 'Комплект для двух фар',
  production_time: '1–2 рабочих дня',
  images: [{ url: '/media/a.webp', alt: 'Лекала для фар' }],
  category: null,
  breadcrumbs: [],
  zones: [],
  attributes: [],
  video_url: null,
  vehicles: [],
  vehicle: null,
  seo: {
    title: 'Лекала для фар AITO M5',
    description: 'Комплект для двух фар',
    canonical: '/product/aito-m5/',
    noindex: false,
  },
}

test('Передаёт цену и доступность товара под заказ в JSON-LD', () => {
  const url = 'https://lekalappf.ru/product/aito-m5/'

  assert.deepEqual(productJsonLd(product, siteUrl), {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: product.name,
    sku: product.article,
    image: ['https://lekalappf.ru/media/a.webp'],
    description: product.description,
    url,
    offers: {
      '@type': 'Offer',
      price: 2490,
      priceCurrency: 'RUB',
      availability: 'https://schema.org/InStock',
      url,
    },
  })
})

test('Пропускает offers для товара без цены', () => {
  assert.equal(Object.hasOwn(productJsonLd({ ...product, price: null }, siteUrl), 'offers'), false)
})

test('Начинает крошки с главной и нумерует только элементы с путём', () => {
  const crumbs = [
    { name: 'Подбор по авто', path: '/cars/' },
    { name: 'Без адреса', path: null },
    { name: 'AITO', path: '/cars/aito/' },
  ]

  assert.deepEqual(breadcrumbJsonLd(crumbs, siteUrl), {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Главная', item: 'https://lekalappf.ru/' },
      { '@type': 'ListItem', position: 2, name: 'Подбор по авто', item: 'https://lekalappf.ru/cars/' },
      { '@type': 'ListItem', position: 3, name: 'AITO', item: 'https://lekalappf.ru/cars/aito/' },
    ],
  })
})
