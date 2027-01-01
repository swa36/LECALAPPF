import assert from 'node:assert/strict'
import test from 'node:test'

import type { components } from '../app/types/api.d.ts'
import { FITS_LIST_LIMIT, documentIcon, fitsToggleLabel, formatFileSize, generationLinkLabel, playableVideos, priceRequestMessage, productBreadcrumbs, productPageHead, productSpecs, safeDocuments } from '../app/utils/productDetail.ts'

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
  videos: [],
  documents: [],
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

test('Ссылка на поколение называет марку, модель и поколение', () => {
  assert.equal(generationLinkLabel(detail.vehicle), 'Все лекала для AITO M5 I 2023-')
  assert.equal(
    generationLinkLabel({ ...detail.vehicle, generation: { ...detail.vehicle.generation, title: ' I  ' } }),
    'Все лекала для AITO M5 I',
  )
})

test('Оставляет поколение ссылкой и завершает крошки текущим товаром', () => {
  assert.deepEqual(productBreadcrumbs(detail).slice(-2), [
    { name: 'I 2023-', path: '/cars/aito/m5/i/' },
    { name: 'Бронеплёнка для фар AITO M5', path: '/cars/aito/m5/i/ppf-42/' },
  ])
})

test('Сохраняет порядок фото в JSON-LD, не задаёт og:image и пропускает Product без цены', () => {
  const priced = productPageHead({ ...detail, price: 2490 }, siteUrl)

  assert.equal(Object.hasOwn(priced, 'meta'), false)
  const documents = priced.script.map(script => JSON.parse(script.innerHTML))
  const product = documents.find(document => document['@type'] === 'Product')
  const breadcrumbs = documents.find(document => document['@type'] === 'BreadcrumbList')
  assert.deepEqual(product.image, [
    'https://lekalappf.ru/media/aito-m5.webp',
    'https://lekalappf.ru/media/ppf-42.webp',
  ])
  assert.equal(product.offers.price, 2490)
  assert.equal(breadcrumbs.itemListElement.at(-1).item, 'https://lekalappf.ru/cars/aito/m5/i/ppf-42/')

  for (const unpricedDetail of [detail, { ...detail, price: 0 }]) {
    const unpricedDocs = productPageHead(unpricedDetail, siteUrl).script.map(script => JSON.parse(script.innerHTML))
    assert.equal(unpricedDocs.some(document => document['@type'] === 'Product'), false)
    assert.equal(unpricedDocs.some(document => document['@type'] === 'BreadcrumbList'), true)
  }
})

test('Предзагружает первое фото товара в head с адаптивным imagesrcset при imageProxy', () => {
  const withProxy = productPageHead(detail, siteUrl, '/thumb')
  assert.deepEqual(withProxy.link, [{
    rel: 'preload',
    as: 'image',
    imagesrcset: '/thumb/card/aito-m5.webp 640w, /thumb/large/aito-m5.webp 1600w',
    imagesizes: '(max-width: 767px) 320px, 800px',
    fetchpriority: 'high',
  }])

  const withoutProxy = productPageHead(detail, siteUrl)
  assert.deepEqual(withoutProxy.link, [{
    rel: 'preload',
    as: 'image',
    href: '/media/aito-m5.webp',
    fetchpriority: 'high',
  }])

  const withoutImages = productPageHead({ ...detail, images: [] }, siteUrl, '/thumb')
  assert.equal(Object.hasOwn(withoutImages, 'link'), false)
})

test('Сохраняет текст описания при безопасной вставке JSON-LD в HTML', () => {
  const description = 'Сравнение: 1 < 2, пример строки </script>'
  const { script } = productPageHead({ ...detail, price: 2490, description }, siteUrl)
  const product = script.find(tag => JSON.parse(tag.innerHTML)['@type'] === 'Product')

  assert.ok(product)
  assert.doesNotMatch(product.innerHTML, /</)
  assert.equal(JSON.parse(product.innerHTML).description, description)
})

type Video = Parameters<typeof playableVideos>[0][number]
const video = (kind: Video['kind'], url: string, src: string | null): Video => ({ kind, title: 'Видео', provider: 'X', url, src })

test('Встраивает только плееры Rutube, VK и YouTube и только свои файлы из /media/', () => {
  const good = [
    video('embed', 'https://rutube.ru/video/a/', 'https://rutube.ru/play/embed/a/'),
    video('embed', 'https://vkvideo.ru/video1_2', 'https://vkvideo.ru/video_ext.php?oid=1&id=2&hd=2'),
    video('embed', 'https://youtu.be/x', 'https://www.youtube-nocookie.com/embed/x'),
    video('file', '/media/video/a.mp4', '/media/video/a.mp4'),
    video('link', 'https://dzen.ru/video/watch/1', null),
  ]
  assert.deepEqual(playableVideos(good), good)
  assert.deepEqual(playableVideos([
    video('embed', 'https://evil.example/', 'https://evil.example/embed'),
    video('embed', 'https://rutube.ru/video/a/', 'http://rutube.ru/play/embed/a/'),
    video('file', 'https://evil.example/a.mp4', 'https://evil.example/a.mp4'),
    video('file', '/media/../secret', '/media/../secret'),
    video('link', 'javascript:void(0)', null),
    video('link', '/film', null),
  ]), [])
})

test('Характеристики: машина, зоны, затем свойства из 1С; пустое не показываем', () => {
  assert.deepEqual(productSpecs({
    ...detail,
    zones: [{ slug: 'front', name: 'Фары' }, { slug: 'rear', name: 'Фонари' }],
    attributes: [{ name: 'Материал', value: 'Полиуретан' }, { name: 'Толщина, мкм', value: '190' }],
  }), [
    { name: 'Автомобиль', value: 'AITO M5 I 2023-' },
    { name: 'Зоны оклейки', value: 'Фары, Фонари' },
    { name: 'Материал', value: 'Полиуретан' },
    { name: 'Толщина, мкм', value: '190' },
  ])
  assert.deepEqual(productSpecs({ ...detail, vehicle: null } as unknown as typeof detail), [])
})

test('Запрос цены называет товар и артикул', () => {
  assert.equal(priceRequestMessage(detail), 'Здравствуйте! Подскажите цену: Бронеплёнка для фар AITO M5, артикул PPF-42.')
})

test('«Подходит также к»: до двух машин списком, больше — выпадающим, на кнопке число машин', () => {
  assert.equal(FITS_LIST_LIMIT, 2)
  assert.equal(fitsToggleLabel(3), '3 автомобиля')
  assert.equal(fitsToggleLabel(5), '5 автомобилей')
  assert.equal(fitsToggleLabel(21), '21 автомобиль')
  assert.equal(fitsToggleLabel(12), '12 автомобилей')
})

type Document = components['schemas']['ProductDocument']
const doc = (url: string): Document => ({ name: 'Инструкция', url, ext: 'pdf', size: 1024 })

test('Файлы инструкций: только свои файлы из /media/', () => {
  const good = [doc('/media/category_docs/1/instr.pdf'), doc('/media/category_docs/1/%D0%98.pdf')]
  assert.deepEqual(safeDocuments(good), good)
  assert.deepEqual(safeDocuments([
    doc('https://evil.example/x.pdf'),
    doc('/media/../settings.py'),
    doc('//evil.example/x.pdf'),
    doc('javascript:alert(1)'),
  ]), [])
})

test('Размер файла по-русски: КБ и МБ', () => {
  assert.equal(formatFileSize(1_258_291), '1,2 МБ')
  assert.equal(formatFileSize(400_000), '391 КБ')
  assert.equal(formatFileSize(900), '1 КБ')
  assert.equal(formatFileSize(null), '')
})

test('Иконка файла по расширению', () => {
  assert.equal(documentIcon('pdf'), 'mdi-file-pdf-box')
  assert.equal(documentIcon('docx'), 'mdi-file-word-box')
  assert.equal(documentIcon('doc'), 'mdi-file-word-box')
  assert.equal(documentIcon('txt'), 'mdi-file-document-outline')
})
