import assert from 'node:assert/strict'
import test from 'node:test'
import {
  articleDate, articleJsonLd, articleLabel, carFromPath, feedFilter, tableOfContents, toggleFilter,
  type BlogArticle, type BlogBlock,
} from '../app/utils/blog.ts'

test('Подпись карточки: машины, виды лекал, «Все марки» без машин', () => {
  assert.equal(articleLabel({ cars: ['BMW', 'Haval'], kinds: ['Салон'] }), 'BMW, Haval · Салон')
  assert.equal(articleLabel({ cars: ['A', 'B', 'C', 'D'], kinds: [] }), 'A, B и ещё 2')
  assert.equal(articleLabel({ cars: [], kinds: ['Кромка дверей'] }), 'Все марки · Кромка дверей')
})

test('Дата статьи по Москве, а не по часам сервера', () => {
  assert.equal(articleDate('2026-12-23T22:30:00Z'), '24 декабря 2026')
  assert.equal(articleDate(null), '')
})

test('Содержание появляется от трёх крупных заголовков', () => {
  const header = (id: string, level = 2): BlogBlock => ({ id, type: 'header', text: id, level })
  assert.deepEqual(tableOfContents([header('a'), header('b'), header('c', 3)]), [])
  assert.deepEqual(tableOfContents([header('a'), header('b'), header('c', 3), header('d')]).map(item => item.id), [
    'section-a', 'section-b', 'section-d',
  ])
})

test('Фильтры ленты: мусор из адреса отбрасывается, повторный клик снимает выбор', () => {
  assert.deepEqual(feedFilter({ make: 'bmw', category: '<script>' }), { make: 'bmw', category: undefined })
  assert.deepEqual(feedFilter({ make: ['bmw', 'audi'] }), { make: undefined, category: undefined })
  assert.deepEqual(toggleFilter({ make: 'bmw' }, 'category', 'salon'), { make: 'bmw', category: 'salon' })
  assert.deepEqual(toggleFilter({ make: 'bmw' }, 'make', 'bmw'), {})
})

test('Машина для блока «Статьи» берётся из адреса поколения', () => {
  assert.equal(carFromPath('/cars/bmw/x5/g05/'), 'bmw/x5/g05')
  assert.equal(carFromPath(undefined), undefined)
})

test('BlogPosting получает абсолютные адреса', () => {
  const article = {
    title: 'Салон', cover: { id: 1, url: '/media/blog/1/a.jpg', width: 10, height: 10 },
    published_at: '2026-12-24T10:00:00+03:00', modified_at: '2026-12-25T10:00:00+03:00',
    seo: { title: 'Салон', description: 'О салоне', canonical: '/blog/salon/', noindex: false, image: null },
  } as unknown as BlogArticle
  const data = articleJsonLd(article, 'https://lekalappf.ru/')
  assert.equal(data.url, 'https://lekalappf.ru/blog/salon/')
  assert.deepEqual(data.image, ['https://lekalappf.ru/media/blog/1/a.jpg'])
  assert.equal(data.dateModified, article.modified_at)
  assert.ok(!('image' in articleJsonLd({ ...article, cover: null }, 'https://lekalappf.ru')))
})
