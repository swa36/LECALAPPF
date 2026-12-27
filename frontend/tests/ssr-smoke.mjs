import assert from 'node:assert/strict'
import { parseArgs } from 'node:util'

const { positionals, values } = parseArgs({
  allowPositionals: true,
  options: { archived: { type: 'string' }, metrika: { type: 'boolean', default: false } },
})

if (positionals.length !== 1 || (values.archived !== undefined && !/^\/product\/[^/?#]+\/$/.test(values.archived))) {
  console.error([
    'Использование: node tests/ssr-smoke.mjs <адрес Nuxt> [--archived=/product/<slug>/] [--metrika]',
    '  NUXT_PUBLIC_SITE_URL — адрес сайта, как у запущенного Nuxt: с ним сверяется источник og:image',
    '    (без переменной — с <адрес Nuxt>).',
    '  --metrika — Nuxt запущен с NUXT_PUBLIC_YANDEX_METRIKA_ID=<любой номер> и NUXT_PUBLIC_YANDEX_VERIFICATION=test-code.',
    '  NUXT_API_INTERNAL_URL — адрес Django (по умолчанию http://127.0.0.1:8000).',
  ].join('\n'))
  process.exit(1)
}

const baseUrl = new URL(positionals[0])
const apiBaseUrl = (process.env.NUXT_API_INTERNAL_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')
const rows = []
// На проде смоук идёт на http://127.0.0.1:3000, а og:image строится от NUXT_PUBLIC_SITE_URL (https://lekalappf.ru).
const siteOrigin = new URL(process.env.NUXT_PUBLIC_SITE_URL || baseUrl.href).origin

async function check(name, path, { status = 200, marker, notMarker, headers, location, noindex = false, assertBody } = {}) {
  const row = { Проверка: name, Адрес: path, Результат: 'OK' }
  const started = performance.now()

  try {
    const response = await fetch(new URL(path, baseUrl), {
      // без Accept: text/html Nuxt отвечает на ошибки JSON-ом, а не страницей
      headers: { Accept: 'text/html', ...headers },
      redirect: 'manual',
      signal: AbortSignal.timeout(15_000),
    })
    row.HTTP = response.status
    const body = await response.text()
    row.мс = Math.round(performance.now() - started)

    assert.equal(response.status, status, `Ожидался HTTP ${status}, получен ${response.status}`)
    if (marker) assert.ok(marker.test(body), `В ответе отсутствует ${marker}`)
    if (notMarker) assert.ok(!notMarker.test(body), `В ответе не должно быть ${notMarker}`)
    if (assertBody) assertBody(body, response)
    if (noindex) {
      const robots = /<meta\b(?=[^>]*\bname="robots")(?=[^>]*\bcontent="noindex\b)[^>]*>/i
      assert.ok(robots.test(body) || /\bnoindex\b/i.test(response.headers.get('x-robots-tag') ?? ''), 'В ответе отсутствует noindex')
    }
    if (location) {
      const actual = response.headers.get('location')
      assert.ok(actual, 'Отсутствует заголовок Location')
      assert.equal(new URL(actual, baseUrl).href, new URL(location, baseUrl).href, `Ожидался Location: ${location}, получен ${actual}`)
    }
  } catch (error) {
    row.Результат = 'Ошибка'
    row.Подробности = error.message
  }

  rows.push(row)
}

async function getApi(path) {
  const response = await fetch(`${apiBaseUrl}/api/v1${path}`, {
    redirect: 'manual',
    signal: AbortSignal.timeout(15_000),
  })
  assert.equal(response.status, 200, `Django ${path}: ожидался HTTP 200, получен ${response.status}`)
  return response.json()
}

const metaContent = (html, attr, name) => {
  for (const tag of html.match(/<meta\b[^>]*>/gi) ?? []) {
    if (new RegExp(`\\s${attr}="${name}"`, 'i').test(tag)) return /\scontent="([^"]*)"/i.exec(tag)?.[1]
  }
}
const jsonLdTypes = html => [...html.matchAll(/<script\b[^>]*\stype="application\/ld\+json"[^>]*>([\s\S]*?)<\/script>/gi)]
  .flatMap(([, json]) => [JSON.parse(json)].flat().map(item => item['@type']))
const expectJsonLd = (...types) => html => {
  const actual = jsonLdTypes(html)
  for (const type of types) assert.ok(actual.includes(type), `Нет JSON-LD ${type}, найдено: ${actual.join(', ') || 'ничего'}`)
}
// В продакшене /media/ отдаёт nginx, в разработке — Django.
async function checkOgImage(name, pageHtmlUrl, pathPattern) {
  const row = { Проверка: name, Адрес: pageHtmlUrl, Результат: 'OK' }
  try {
    const html = await (await fetch(new URL(pageHtmlUrl, baseUrl), { signal: AbortSignal.timeout(15_000) })).text()
    const image = metaContent(html, 'property', 'og:image')
    assert.ok(image, 'Нет og:image')
    const imageUrl = new URL(image)
    assert.equal(imageUrl.origin, siteOrigin, `og:image на другом источнике: ${image}`)
    assert.match(imageUrl.pathname, pathPattern, `Неожиданный путь og:image: ${imageUrl.pathname}`)
    assert.equal(metaContent(html, 'property', 'og:image:width'), '1200', 'og:image:width')
    assert.equal(metaContent(html, 'property', 'og:image:height'), '630', 'og:image:height')
    assert.equal(metaContent(html, 'property', 'og:image:type'), 'image/jpeg', 'og:image:type')
    const media = await fetch(`${process.env.SMOKE_MEDIA_ORIGIN || apiBaseUrl}${imageUrl.pathname}`, { signal: AbortSignal.timeout(30_000) })
    row.HTTP = media.status
    assert.equal(media.status, 200, `Django ${imageUrl.pathname}: HTTP ${media.status}`)
    assert.equal(media.headers.get('content-type'), 'image/jpeg', `Content-Type: ${media.headers.get('content-type')}`)
    const bytes = new Uint8Array(await media.arrayBuffer())
    assert.ok(bytes[0] === 0xff && bytes[1] === 0xd8, 'Это не JPEG')
    row.Подробности = imageUrl.pathname
  } catch (error) {
    row.Результат = 'Ошибка'
    row.Подробности = error.message
  }
  rows.push(row)
}

const canonicalOf = path => new RegExp(`<link\\b[^>]*\\srel="canonical"[^>]*href="https?://[^"/]+${path}"`, 'i')
await check('Главная', '/', { marker: /<h1\b/i })
await check('Главная: og:image по умолчанию и JSON-LD', '/', {
  marker: /<meta\b(?=[^>]*\sproperty="og:image")(?=[^>]*\scontent="https?:\/\/[^"]*\/og-default\.jpg")[^>]*>/i,
  assertBody: html => {
    expectJsonLd('Organization', 'WebSite')(html)
    assert.equal(metaContent(html, 'property', 'og:site_name'), 'LEKALA PPF', 'og:site_name')
    assert.equal(metaContent(html, 'property', 'og:locale'), 'ru_RU', 'og:locale')
    assert.equal(metaContent(html, 'name', 'twitter:card'), 'summary_large_image', 'twitter:card')
  },
})
await check('Главная: Метрика', '/', values.metrika
  ? {
      marker: /<link\b(?=[^>]*\srel="preconnect")(?=[^>]*mc\.yandex\.ru)[^>]*>/i,
      assertBody: html => assert.equal(metaContent(html, 'name', 'yandex-verification'), 'test-code', 'yandex-verification'),
    }
  : {
      notMarker: /mc\.yandex\.ru/i,
      assertBody: html => assert.equal(metaContent(html, 'name', 'yandex-verification'), undefined, 'yandex-verification без переменной'),
    })
await check('Главная: новинки', '/', {
  marker: /<section\b[^>]*>\s*<h2\b[^>]*>\s*Новинки\s*<\/h2>(?:(?!<\/section>)[\s\S])*?<a\b[^>]*\shref="\/(?:product|cars(?:\/[^/"?#]+){3})\/[^/"?#]+\/"/i,
})
await check('Главная: canonical без меток', '/?utm_source=test', { marker: canonicalOf('/') })
await check('Марки: canonical без меток', '/cars/?from=test', { marker: canonicalOf('/cars/') })

try {
  const [make] = await getApi('/cars/')
  assert.ok(make, 'В API нет марки с видимыми товарами')

  const canonical = /<link\b[^>]*\srel="canonical"/i
  await check('Марка', make.path, { marker: canonical, assertBody: expectJsonLd('BreadcrumbList') })
  const { models: [model] } = await getApi(make.path)
  assert.ok(model, `У марки ${make.path} нет модели`)

  await check('Модель', model.path, { marker: canonical, assertBody: expectJsonLd('BreadcrumbList') })
  const { generations: [generation] } = await getApi(model.path)
  assert.ok(generation, `У модели ${model.path} нет поколения`)
  await check('Поколение', generation.path, { marker: canonical, assertBody: expectJsonLd('BreadcrumbList') })

  const { results } = await getApi(`/products/?${new URLSearchParams({ make: make.slug, with_price: '1', page_size: '1' })}`)
  const [link] = results
  assert.equal(link?.kind, 'link', `У марки ${make.path} нет карточки под машину`)
  await check('Карточка под машину', link.path, {
    marker: /<script\b[^>]*\stype="application\/ld\+json"/i,
    assertBody: expectJsonLd('Product', 'BreadcrumbList'),
  })
  await checkOgImage('Карточка под машину: og:image', link.path, /^\/media\/og\/[^/]+\.jpg$/)
  await check('Карточка под машину без слеша', link.path.slice(0, -1), { status: 301, location: link.path })

  const { results: products } = await getApi('/products/?with_price=1&page_size=50')
  const product = products.find(item => item.kind === 'product' && item.image)
  if (product) {
    await check('Товар: JSON-LD', product.path, { assertBody: expectJsonLd('Product', 'BreadcrumbList') })
    await checkOgImage('Товар: og:image', product.path, /^\/media\/og\/[^/]+\.jpg$/)
  } else {
    rows.push({
      Проверка: 'Товар: og:image',
      Результат: 'Ошибка',
      Подробности: 'Нет товара с фото среди первых 50 — проверка og:image товара не выполнена',
    })
  }

  const [, cars, makeSlug, modelSlug, , productSlug] = link.path.split('/')
  assert.ok(cars === 'cars' && makeSlug && modelSlug && productSlug, `Неожиданный адрес карточки ${link.path}`)
  await check('Удалённая связка', `/cars/${makeSlug}/${modelSlug}/no-such-gen/${productSlug}/`, {
    status: 301,
    location: `/product/${productSlug}/`,
  })
} catch (error) {
  rows.push({ Проверка: 'Выбор автомобиля и карточки из API', Результат: 'Ошибка', Подробности: error.message })
}

await check('Неизвестный товар', '/product/no-such-product/', { status: 404, noindex: true })
if (values.archived) await check('Архивный товар', values.archived, { status: 410 })

await check('Доставка', '/delivery/', { marker: /<h1\b/i })
await check('Старый адрес доставки', '/info/delivery/', { status: 301, location: '/delivery/' })
await check('Неизвестный адрес верхнего уровня', '/no-such-page/', { status: 404, noindex: true })

await check('Вход', '/login/', { marker: /<h1\b/i, noindex: true })
await check('Завершение входа', '/login/social/', { marker: /Вход не завершён/, noindex: true })
await check('Регистрация', '/register/', { marker: /<h1\b/i, noindex: true })
await check('Корзина', '/cart/', { marker: /<h1\b[^>]*>\s*Корзина\s*<\/h1>/i, noindex: true })
await check('Корзина без слеша', '/cart', { status: 301, location: '/cart/' })
await check('Каталог без слеша с запросом', '/catalog?page=2', { status: 301, location: '/catalog/?page=2' })
await check('Товар без слеша', '/product/no-such-product', { status: 301, location: '/product/no-such-product/' })
await check('Результат оформления со счётом', '/checkout/result/?status=invoice&number=LP-000001', {
  marker: /<h1\b[^>]*>\s*Заказ оформлен\s*<\/h1>/i,
  noindex: true,
})
await check('Неизвестная ссылка оплаты', '/pay/00000000-0000-0000-0000-000000000000/', { status: 404 })
await check('Восстановление пароля', '/password-reset/', { marker: /<h1\b/i, noindex: true })
await check('Подтверждение сброса пароля', '/password-reset/confirm/', { marker: /<h1\b/i, noindex: true })
await check('Кабинет без входа', '/account/', {
  status: 302,
  location: '/login/?next=/account/',
  noindex: true,
})

await check('Тёмная тема', '/', {
  headers: { Cookie: 'lekala_theme=dark' },
  marker: /<div\b[^>]*\sclass="v-application\s[^"<>]*\bv-theme--dark\b[^"<>]*"/i,
})
await check('Карта сайта', '/sitemap.xml', { marker: /<urlset\b/ })
await check('Карта сайта: lastmod', '/sitemap.xml', { marker: /<lastmod>[^<]+<\/lastmod>/ })
await check('Правила для роботов', '/robots.txt', { marker: /^Sitemap:/m })
await check('Правила для роботов: закрытые разделы', '/robots.txt', {
  assertBody: body => {
    for (const path of ['/api/', '/search/', '/cart/', '/checkout/', '/pay/', '/account/', '/login/', '/register/', '/password-reset/']) {
      assert.ok(body.includes(`Disallow: ${path}`), `Нет Disallow: ${path}`)
    }
  },
})

console.table(rows)
if (rows.some(row => row.Результат === 'Ошибка')) process.exitCode = 1
