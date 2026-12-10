import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import {
  TITLE_SUFFIX,
  buildErrorPageHead,
  captureServerHead,
  resetCapturedServerHead,
  snapshotSeoHead,
} from '../app/utils/errorHead.ts'

// Заглушка DOM: нужны только title и выборка мета-тегов.
function fakeDocument(title: string, tags: Array<Record<string, string>> = []) {
  return {
    title,
    querySelectorAll(selector: string) {
      const wanted = selector.startsWith('link')
        ? (tag: Record<string, string>) => tag.tag === 'link' && tag.rel === 'canonical'
        : (tag: Record<string, string>) => tag.tag !== 'link' && (tag.name || tag.property)

      return tags.filter(wanted).map(tag => ({
        getAttribute: (name: string) => tag[name] ?? null,
      }))
    },
  }
}

test('TITLE_SUFFIX совпадает с titleTemplate из nuxt.config.ts', () => {
  const config = readFileSync(new URL('../nuxt.config.ts', import.meta.url), 'utf8')
  assert.ok(config.includes(`titleTemplate: '%s${TITLE_SUFFIX}'`))
})

test('снимок берёт title без хвоста, мету, og, twitter и canonical', () => {
  const head = snapshotSeoHead(fakeDocument('Лекала для фар AITO M5 | LEKALA PPF', [
    { tag: 'meta', name: 'description', content: 'Готовые лекала PPF' },
    { tag: 'meta', name: 'robots', content: 'index, follow' },
    { tag: 'meta', name: 'viewport', content: 'width=device-width' },
    { tag: 'meta', property: 'og:title', content: 'Лекала для фар AITO M5' },
    { tag: 'meta', property: 'twitter:card', content: 'summary' },
    { tag: 'link', rel: 'canonical', href: 'https://lekalappf.ru/product/aito-m5/' },
  ]))

  assert.equal(head?.title, 'Лекала для фар AITO M5')
  assert.deepEqual(head?.meta, [
    { name: 'description', content: 'Готовые лекала PPF' },
    { name: 'robots', content: 'index, follow' },
    { property: 'og:title', content: 'Лекала для фар AITO M5' },
    { property: 'twitter:card', content: 'summary' },
  ])
  assert.deepEqual(head?.link, [{ rel: 'canonical', href: 'https://lekalappf.ru/product/aito-m5/' }])
})

test('снимок пропускает пустые теги и не создаётся без заголовка', () => {
  const head = snapshotSeoHead(fakeDocument('Товар | LEKALA PPF', [
    { tag: 'meta', name: 'description', content: '' },
    { tag: 'meta', property: 'og:title', content: '' },
    { tag: 'link', rel: 'canonical', href: '' },
  ]))
  assert.deepEqual(head?.meta, [])
  assert.deepEqual(head?.link, [])
  assert.equal(snapshotSeoHead(fakeDocument('   ')), null)
  assert.equal(snapshotSeoHead(undefined), null)
})

test('404 и 410 говорят, что страницы нет, и на сервере, и на клиенте', () => {
  for (const isServer of [true, false]) {
    const head = buildErrorPageHead({
      isServer,
      gone: true,
      title: 'Страница не найдена',
      serverHead: snapshotSeoHead(fakeDocument('Товар | LEKALA PPF')),
    })
    assert.deepEqual(head, {
      title: 'Страница не найдена',
      meta: [{ name: 'robots', content: 'noindex, follow' }],
    })
  }
})

test('5xx на сервере: только заголовок, без noindex', () => {
  const head = buildErrorPageHead({ isServer: true, gone: false, title: 'Сервис недоступен' })
  assert.deepEqual(head, { title: 'Сервис недоступен' })
})

test('5xx на клиенте: ровно снимок сервера', () => {
  const serverHead = snapshotSeoHead(fakeDocument('Товар | LEKALA PPF', [
    { tag: 'meta', name: 'description', content: 'Описание' },
  ]))
  const head = buildErrorPageHead({ isServer: false, gone: false, title: 'Ошибка', serverHead })
  assert.deepEqual(head, serverHead)
})

test('снимок, взятый до старта приложения, доступен error.vue позже', () => {
  resetCapturedServerHead()
  try {
    captureServerHead(fakeDocument('Рамки Porsche | LEKALA PPF', [
      { tag: 'meta', name: 'description', content: 'Рамки' },
    ]))
    const head = buildErrorPageHead({ isServer: false, gone: false, title: 'Ошибка' })
    assert.equal(head.title, 'Рамки Porsche')
    assert.deepEqual(head.meta, [{ name: 'description', content: 'Рамки' }])
  } finally {
    resetCapturedServerHead()
  }
})

test('клиент без снимка ничего не меняет', () => {
  resetCapturedServerHead()
  assert.deepEqual(buildErrorPageHead({ isServer: false, gone: false, title: 'Ошибка' }), {})
})
