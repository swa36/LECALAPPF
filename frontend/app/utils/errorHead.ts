// Мета, которую страница отдала поисковику. Всё остальное (viewport, charset,
// счётчики) живёт в app.head и при смене страницы никуда не девается.
const KEPT_META_NAMES = /^(description|keywords|robots)$/i
const KEPT_META_PROPERTIES = /^(og:|twitter:)/i

type ElementLike = { getAttribute(name: string): string | null }
type DocumentLike = {
  title?: string
  querySelectorAll(selector: string): ArrayLike<ElementLike> & Iterable<ElementLike>
}

export type ErrorPageHead = {
  title?: string
  meta?: Array<Record<string, string>>
  link?: Array<{ rel: 'canonical', href: string }>
}

// Хвост, который titleTemplate из nuxt.config добавляет к любому заголовку.
// В DOM он уже есть, а unhead приклеит его снова — поэтому перед возвратом
// заголовка в `<head>` хвост отрезаем. Совпадение с шаблоном стережёт тест.
export const TITLE_SUFFIX = ' | LEKALA PPF'

export function stripTitleSuffix(title: string): string {
  return title.endsWith(TITLE_SUFFIX) ? title.slice(0, -TITLE_SUFFIX.length) : title
}

/**
 * Снимает со страницы мету, поставленную сервером.
 *
 * Когда у робота срывается загрузка JS-чанка страницы, приложение
 * поднимается заново, а unhead убирает записи страницы: description, og:*,
 * canonical исчезают, заголовок откатывается к шаблону. Снимок делается до
 * монтирования, поэтому в DOM ещё лежит то, что пришло из SSR.
 */
export function snapshotSeoHead(doc: DocumentLike | null | undefined): ErrorPageHead | null {
  const title = String(doc?.title ?? '').trim()
  if (!doc || !title) return null

  const meta: NonNullable<ErrorPageHead['meta']> = []

  for (const tag of Array.from(doc.querySelectorAll('meta[name], meta[property]'))) {
    const content = tag.getAttribute('content')
    if (!content) continue

    const name = tag.getAttribute('name')
    if (name && KEPT_META_NAMES.test(name)) {
      meta.push({ name, content })
      continue
    }

    const property = tag.getAttribute('property')
    if (property && KEPT_META_PROPERTIES.test(property)) meta.push({ property, content })
  }

  const link: NonNullable<ErrorPageHead['link']> = []
  for (const tag of Array.from(doc.querySelectorAll('link[rel="canonical"]'))) {
    const href = tag.getAttribute('href')
    if (href) link.push({ rel: 'canonical', href })
  }

  // Заголовок снят из DOM вместе с хвостом шаблона; отдаём его без хвоста,
  // чтобы unhead собрал ровно то же, что было.
  return { title: stripTitleSuffix(title), meta, link }
}

// Снимок живёт в модуле, потому что снять его и воспользоваться им нужно в
// разные моменты: снимает плагин до монтирования, а спрашивает error.vue
// позже — когда `<head>` уже пуст и брать оттуда нечего.
let capturedServerHead: ErrorPageHead | null = null

/** Запоминает серверную мету. Вызывается один раз, до старта приложения. */
export function captureServerHead(doc: DocumentLike | null | undefined): ErrorPageHead | null {
  capturedServerHead = snapshotSeoHead(doc)
  return capturedServerHead
}

export function getCapturedServerHead(): ErrorPageHead | null {
  return capturedServerHead
}

// Только для тестов: между проверками состояние модуля надо обнулять.
export function resetCapturedServerHead(): void {
  capturedServerHead = null
}

/**
 * Что страница ошибки делает с `<head>`.
 *
 * `gone` — статус 404 или 410: страницы правда нет, заголовок должен об этом
 * сказать, а поисковику нужен `noindex, follow`. Это верно и на сервере, и на
 * клиенте (переход внутри сайта).
 *
 * 5xx на сервере — обычная страница ошибки со своим заголовком: статус
 * честный, робот его видит и придёт позже, поэтому `noindex` не ставим.
 *
 * 5xx на клиенте — HTML уже отдан с кодом 200 и правильной метой, а error.vue
 * появляется, когда у робота сорвался JS-чанк. Робот снимает `<title>` с DOM
 * после выполнения скриптов и вместо названия товара забрал бы «Ошибка
 * сервера». Менять статус поздно, поэтому отдаём снимок серверной меты как есть.
 */
export function buildErrorPageHead(options: {
  isServer: boolean
  gone: boolean
  title: string
  serverHead?: ErrorPageHead | null
}): ErrorPageHead {
  const { isServer, gone, title } = options

  if (gone) {
    return { title, meta: [{ name: 'robots', content: 'noindex, follow' }] }
  }

  if (isServer) return { title }

  // Клиент, не 404/410. После перехода внутри сайта снимок — это мета первой
  // серверной страницы, а не текущей: так задумано (как в VDF). Пользователь
  // не робот и заголовка вкладки не заметит, а роботу важна мета исходной
  // страницы, которую он получил с сервера.
  // Снимка нет только если приложение стартовало без серверной меты —
  // тогда и сохранять нечего.
  return options.serverHead ?? getCapturedServerHead() ?? {}
}
