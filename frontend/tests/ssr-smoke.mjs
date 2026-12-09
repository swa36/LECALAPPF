import assert from 'node:assert/strict'
import { parseArgs } from 'node:util'

const { positionals, values } = parseArgs({
  allowPositionals: true,
  options: { archived: { type: 'string' } },
})

if (positionals.length !== 1 || (values.archived !== undefined && !/^\/product\/[^/?#]+\/$/.test(values.archived))) {
  console.error('Использование: node tests/ssr-smoke.mjs <адрес Nuxt> [--archived=/product/<slug>/]')
  process.exit(1)
}

const baseUrl = new URL(positionals[0])
const apiBaseUrl = (process.env.NUXT_API_INTERNAL_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')
const rows = []

async function check(name, path, { status = 200, marker, headers, location, noindex = false } = {}) {
  const row = { Проверка: name, Адрес: path, Результат: 'OK' }
  const started = performance.now()

  try {
    const response = await fetch(new URL(path, baseUrl), {
      headers,
      redirect: 'manual',
      signal: AbortSignal.timeout(15_000),
    })
    row.HTTP = response.status
    const body = await response.text()
    row.мс = Math.round(performance.now() - started)

    assert.equal(response.status, status, `Ожидался HTTP ${status}, получен ${response.status}`)
    if (marker) assert.ok(marker.test(body), `В ответе отсутствует ${marker}`)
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

const canonicalOf = path => new RegExp(`<link\\b[^>]*\\srel="canonical"[^>]*href="https?://[^"/]+${path}"`, 'i')
await check('Главная', '/', { marker: /<h1\b/i })
await check('Главная: новинки', '/', {
  marker: /<section\b[^>]*>\s*<h2\b[^>]*>\s*Новинки\s*<\/h2>(?:(?!<\/section>)[\s\S])*?<a\b[^>]*\shref="\/product\/[^/"?#]+\/"/i,
})
await check('Главная: canonical без меток', '/?utm_source=test', { marker: canonicalOf('/') })
await check('Марки: canonical без меток', '/cars/?from=test', { marker: canonicalOf('/cars/') })

try {
  const [make] = await getApi('/cars/')
  assert.ok(make, 'В API нет марки с видимыми товарами')

  const canonical = /<link\b[^>]*\srel="canonical"/i
  await check('Марка', make.path, { marker: canonical })
  const { models: [model] } = await getApi(make.path)
  assert.ok(model, `У марки ${make.path} нет модели`)

  await check('Модель', model.path, { marker: canonical })
  const { generations: [generation] } = await getApi(model.path)
  assert.ok(generation, `У модели ${model.path} нет поколения`)
  await check('Поколение', generation.path, { marker: canonical })

  const { results } = await getApi(`/products/?${new URLSearchParams({ make: make.slug, page_size: '1' })}`)
  const [link] = results
  assert.equal(link?.kind, 'link', `У марки ${make.path} нет карточки под машину`)
  await check('Карточка под машину', link.path, { marker: /<script\b[^>]*\stype="application\/ld\+json"/i })

  const [, cars, makeSlug, modelSlug, , productSlug] = link.path.split('/')
  assert.ok(cars === 'cars' && makeSlug && modelSlug && productSlug, `Неожиданный адрес карточки ${link.path}`)
  await check('Удалённая связка', `/cars/${makeSlug}/${modelSlug}/no-such-gen/${productSlug}/`, {
    status: 301,
    location: `/product/${productSlug}/`,
  })
} catch (error) {
  rows.push({ Проверка: 'Выбор автомобиля и карточки из API', Результат: 'Ошибка', Подробности: error.message })
}

await check('Неизвестный товар', '/product/no-such-product/', { status: 404 })
if (values.archived) await check('Архивный товар', values.archived, { status: 410 })

await check('Доставка', '/delivery/', { marker: /<h1\b/i })
await check('Старый адрес доставки', '/info/delivery/', { status: 301, location: '/delivery/' })
await check('Неизвестный адрес верхнего уровня', '/no-such-page/', { status: 404 })

await check('Вход', '/login/', { marker: /<h1\b/i, noindex: true })
await check('Регистрация', '/register/', { marker: /<h1\b/i, noindex: true })
await check('Корзина', '/cart/', { marker: /<h1\b[^>]*>\s*Корзина\s*<\/h1>/i, noindex: true })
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
await check('Правила для роботов', '/robots.txt', { marker: /^Sitemap:/m })

console.table(rows)
if (rows.some(row => row.Результат === 'Ошибка')) process.exitCode = 1
