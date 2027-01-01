import assert from 'node:assert/strict'
import test from 'node:test'

import type { components } from '../app/types/api.d.ts'
import { breadcrumbJsonLd, jsonLdScripts, organizationJsonLd, productJsonLd, websiteJsonLd } from '../app/utils/jsonld.ts'
import { SITE } from '../app/utils/site.ts'

const siteUrl = 'https://lekalappf.ru/'
const product: components['schemas']['ProductDetail'] = {
  kind: 'product',
  slug: 'aito-m5',
  path: '/product/aito-m5/',
  name: 'Лекала для фар AITO M5',
  article: 'PPF-42',
  price: 2490,
  description: 'Комплект для двух фар',
  production_time: 'В наличии',
  images: [{ url: '/media/a.webp', alt: 'Лекала для фар' }],
  category: null,
  breadcrumbs: [],
  analytics_category: '',
  zones: [],
  attributes: [],
  videos: [],
  documents: [],
  vehicles: [],
  reviews: [],
  vehicle: null,
  cart_item: { product: 'aito-m5', applicability: null },
  seo: {
    title: 'Лекала для фар AITO M5',
    description: 'Комплект для двух фар',
    canonical: '/product/aito-m5/',
    noindex: false,
    image: null,
  },
}

test('Передаёт цену, наличие, доставку и возврат товара в JSON-LD', () => {
  const url = 'https://lekalappf.ru/product/aito-m5/'

  assert.deepEqual(productJsonLd(product, siteUrl), {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: product.name,
    sku: product.article,
    image: ['https://lekalappf.ru/media/a.webp'],
    description: product.description,
    url,
    brand: { '@type': 'Brand', name: 'LEKALA PPF' },
    offers: {
      '@type': 'Offer',
      price: 2490,
      priceCurrency: 'RUB',
      availability: 'https://schema.org/InStock',
      url,
      seller: { '@type': 'Organization', name: 'LEKALA PPF' },
      shippingDetails: {
        '@type': 'OfferShippingDetails',
        shippingRate: {
          '@type': 'MonetaryAmount',
          value: 500,
          currency: 'RUB',
        },
        shippingDestination: {
          '@type': 'DefinedRegion',
          addressCountry: ['RU', 'BY', 'KZ'],
        },
        deliveryTime: {
          '@type': 'ShippingDeliveryTime',
          handlingTime: { '@type': 'QuantitativeValue', minValue: 0, maxValue: 2, unitCode: 'DAY' },
          transitTime: { '@type': 'QuantitativeValue', minValue: 2, maxValue: 7, unitCode: 'DAY' },
        },
      },
      hasMerchantReturnPolicy: {
        '@type': 'MerchantReturnPolicy',
        applicableCountry: ['RU', 'BY', 'KZ'],
        returnPolicyCategory: 'https://schema.org/MerchantReturnFiniteReturnWindow',
        merchantReturnDays: 14,
        returnMethod: 'https://schema.org/ReturnByMail',
        returnFees: 'https://schema.org/ReturnFeesCustomerResponsibility',
        merchantReturnLink: 'https://lekalappf.ru/delivery/',
      },
    },
  })
})

test('Добавляет aggregateRating и review в JSON-LD при наличии отзывов', () => {
  const withReviews = {
    ...product,
    reviews: [
      { id: 1, source_name: 'Wildberries', rating: 5, date: '2026-12-10', text: 'Отличные лекала', pros: 'Точный рез', cons: '', photos: [] },
      { id: 2, source_name: '', rating: 4, date: '2026-12-12', text: '', pros: '', cons: 'Шло долго', photos: [] },
    ],
  }
  const data = productJsonLd(withReviews, siteUrl)
  assert.deepEqual(data.aggregateRating, {
    '@type': 'AggregateRating',
    ratingValue: 4.5,
    reviewCount: 2,
    bestRating: 5,
    worstRating: 1,
  })
  assert.deepEqual(data.review, [
    {
      '@type': 'Review',
      author: { '@type': 'Person', name: 'Wildberries' },
      datePublished: '2026-12-10',
      reviewRating: { '@type': 'Rating', ratingValue: 5, bestRating: 5, worstRating: 1 },
      reviewBody: 'Отличные лекала\nДостоинства: Точный рез',
    },
    {
      '@type': 'Review',
      author: { '@type': 'Person', name: 'Покупатель' },
      datePublished: '2026-12-12',
      reviewRating: { '@type': 'Rating', ratingValue: 4, bestRating: 5, worstRating: 1 },
      reviewBody: 'Недостатки: Шло долго',
    },
  ])
  assert.equal(Object.hasOwn(productJsonLd(product, siteUrl), 'aggregateRating'), false)
})

test('Копия товара для другого поколения называет в JSON-LD главный адрес', () => {
  const copy = { ...product, path: '/cars/aito/m5/ii/aito-m5/', seo: { ...product.seo, canonical: '/cars/aito/m5/i/aito-m5/' } }
  const data = productJsonLd(copy, siteUrl)
  assert.equal(data.url, 'https://lekalappf.ru/cars/aito/m5/i/aito-m5/')
  assert.equal(data.offers!.url, data.url)
})

test('Не обещает наличие, если вместо него настроен срок изготовления', () => {
  const data = productJsonLd({ ...product, production_time: '1–2 рабочих дня' }, siteUrl)
  assert.equal(Object.hasOwn(data.offers!, 'availability'), false)
})

test('Пропускает offers для товара без цены', () => {
  assert.equal(Object.hasOwn(productJsonLd({ ...product, price: 0 }, siteUrl), 'offers'), false)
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

test('Добавляет характеристики товара как PropertyValue', () => {
  const attributes = [{ name: 'Материал', value: 'TPU' }, { name: 'Толщина', value: '190 мкм' }]

  assert.deepEqual(productJsonLd({ ...product, attributes }, siteUrl).additionalProperty, [
    { '@type': 'PropertyValue', name: 'Материал', value: 'TPU' },
    { '@type': 'PropertyValue', name: 'Толщина', value: '190 мкм' },
  ])
  assert.equal(Object.hasOwn(productJsonLd(product, siteUrl), 'additionalProperty'), false)
})

test('Описывает организацию с адресом, часами работы и соцсетями', () => {
  assert.deepEqual(organizationJsonLd(siteUrl), {
    '@context': 'https://schema.org',
    '@type': 'AutoPartsStore',
    name: 'LEKALA PPF',
    url: 'https://lekalappf.ru/',
    logo: 'https://lekalappf.ru/brand/logo.png',
    telephone: '+79005729229',
    email: 'info@lekalappf.ru',
    address: {
      '@type': 'PostalAddress',
      postalCode: '248008',
      addressLocality: 'Калуга',
      streetAddress: 'ул. Механизаторов, 40',
      addressCountry: 'RU',
    },
    openingHoursSpecification: [{
      '@type': 'OpeningHoursSpecification',
      dayOfWeek: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'],
      opens: '09:00',
      closes: '18:00',
    }],
    sameAs: SITE.socials.map(social => social.href),
  })
})

test('Описывает сайт с поиском', () => {
  assert.deepEqual(websiteJsonLd(siteUrl), {
    '@context': 'https://schema.org',
    '@type': 'WebSite',
    url: 'https://lekalappf.ru/',
    name: 'LEKALA PPF',
    potentialAction: {
      '@type': 'SearchAction',
      target: { '@type': 'EntryPoint', urlTemplate: 'https://lekalappf.ru/search/?q={search_term_string}' },
      'query-input': 'required name=search_term_string',
    },
  })
})

test('Экранирует закрывающий тег script в данных JSON-LD', () => {
  const [tag] = jsonLdScripts([{ '@type': 'Thing', name: '</script><b>' }])

  assert.equal(tag.key, 'Thing')
  assert.equal(tag.type, 'application/ld+json')
  assert.equal(tag.innerHTML.includes('<'), false)
  assert.equal(JSON.parse(tag.innerHTML).name, '</script><b>')
})

test('Без описания товара берёт description из SEO, пробелы описанием не считает', () => {
  assert.equal(productJsonLd({ ...product, description: '' }, siteUrl).description, product.seo.description)
  assert.equal(productJsonLd({ ...product, description: ' \n ' }, siteUrl).description, product.seo.description)
})

test('Артикул с пробелом отдаёт в sku без пробелов, пустой артикул пропускает', () => {
  assert.equal(productJsonLd({ ...product, article: 'GCS821 F' }, siteUrl).sku, 'GCS821-F')
  assert.equal(productJsonLd({ ...product, article: ' GGS520  S ' }, siteUrl).sku, 'GGS520-S')
  assert.equal(Object.hasOwn(productJsonLd({ ...product, article: '   ' }, siteUrl), 'sku'), false)
})
