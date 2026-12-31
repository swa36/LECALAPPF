// Политика CSP витрины. Встроенные скрипты Nuxt (window.__NUXT__, высота шапки) получают nonce
// на каждый ответ, внешние источники перечислены явно.
// Режим — NUXT_CSP_MODE: report (по умолчанию, ничего не блокирует, нарушения приходят
// в /csp-report/) или enforce. Строгий режим включать после проверки по
// docs/deploy/production-checklist.md.

export const CSP_REPORT_PATH = '/csp-report/'

const YANDEX_MAPS = ['https://api-maps.yandex.ru', 'https://suggest-maps.yandex.ru', 'https://*.maps.yandex.net']
const METRIKA = ['https://mc.yandex.ru', 'https://mc.yandex.com']
const METRIKA_WS = ['wss://mc.yandex.ru', 'wss://mc.yandex.com']
// Домены Яндекс Метрики для воспроизведения Вебвизора 2.0 и карты кликов во фрейме.
const METRIKA_FRAME_ANCESTORS = [
  "'self'",
  'https://metrika.yandex.ru', 'https://metrika.yandex.by',
  'https://metrica.yandex.com', 'https://metrica.yandex.com.tr',
  'https://metrica.yandex.kz', 'https://metrica.yandex.uz', 'https://metrica.ya.ru',
  'https://webvisor.com', 'https://*.webvisor.com',
]

export function cspPolicy(nonce: string): string {
  const directives: Record<string, string[]> = {
    'default-src': ["'self'"],
    // Метрика (tag.js с mc.yandex.ru и yastatic.net), Яндекс Карты при оформлении, виджет CloudPayments.
    'script-src': ["'self'", `'nonce-${nonce}'`, 'https://mc.yandex.ru', 'https://yastatic.net', ...YANDEX_MAPS,
      'https://widget.cloudpayments.ru'],
    // Vuetify ставит стили в атрибуты style: без 'unsafe-inline' вёрстка ломается.
    'style-src': ["'self'", "'unsafe-inline'"],
    'img-src': ["'self'", 'data:', 'blob:', 'https:'],
    'font-src': ["'self'", 'data:'],
    'connect-src': ["'self'", ...METRIKA, ...METRIKA_WS, ...YANDEX_MAPS, 'https://*.cloudpayments.ru'],
    // Плееры Rutube, VK Видео и YouTube в карточках, вебвизор Метрики, окно оплаты.
    'frame-src': ['blob:', 'https://widget.cloudpayments.ru', 'https://*.cloudpayments.ru', ...METRIKA,
      'https://api-maps.yandex.ru', 'https://rutube.ru', 'https://vkvideo.ru', 'https://www.youtube-nocookie.com'],
    'worker-src': ["'self'", 'blob:'],
    'media-src': ["'self'"],
    'object-src': ["'none'"],
    'base-uri': ["'self'"],
    'form-action': ["'self'"],
    'frame-ancestors': METRIKA_FRAME_ANCESTORS,
    'report-uri': [CSP_REPORT_PATH],
    'report-to': ['csp'],
  }
  return Object.entries(directives).map(([name, values]) => `${name} ${values.join(' ')}`).join('; ')
}

export function cspHeaderName(mode: string | undefined): string {
  return mode === 'enforce' ? 'Content-Security-Policy' : 'Content-Security-Policy-Report-Only'
}

const SCRIPT_WITHOUT_NONCE = /<script(?=[\s>])(?![^>]*\snonce=)/g

/** Ставит nonce в теги <script>, которые Nuxt собрал из useHead и данных страницы. */
export function addScriptNonce(chunk: string, nonce: string): string {
  return chunk.replace(SCRIPT_WITHOUT_NONCE, `<script nonce="${nonce}"`)
}

type Violation = Record<string, unknown>

const UUID = /[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}/gi

/** Адрес для журнала: без запроса и якоря, токен оплаты в пути скрыт. */
function safeUrl(value: unknown, originOnly = false): string {
  const text = typeof value === 'string' ? value : ''
  if (!text) return '-'
  if (!/^https?:/i.test(text)) return text.slice(0, 40)
  try {
    const url = new URL(text)
    return originOnly ? url.origin : `${url.origin}${url.pathname.replace(UUID, ':token')}`
  } catch {
    return '-'
  }
}

/** Строки журнала из тела отчёта: report-uri ({"csp-report": …}) и Reporting API ([{type, body}]). */
export function cspReportLines(payload: unknown): string[] {
  const reports: Violation[] = Array.isArray(payload)
    ? payload.filter((item) => item?.type === 'csp-violation').map((item) => item.body ?? {})
    : payload && typeof payload === 'object' && 'csp-report' in payload
      ? [(payload as { 'csp-report': Violation })['csp-report'] ?? {}]
      : []
  return reports.slice(0, 20).map((report) => {
    const directive = report.effectiveDirective ?? report['effective-directive'] ?? report['violated-directive']
    const blocked = report.blockedURL ?? report['blocked-uri']
    const page = report.documentURL ?? report['document-uri']
    const source = report.sourceFile ?? report['source-file']
    const line = report.lineNumber ?? report['line-number'] ?? ''
    const disposition = report.disposition ?? 'enforce'
    return [
      `CSP ${String(disposition).slice(0, 10)} ${String(directive ?? '-').slice(0, 40)}`,
      `blocked=${safeUrl(blocked, true)}`,
      `page=${safeUrl(page)}`,
      `source=${safeUrl(source)}:${String(line).slice(0, 8)}`,
    ].join(' ')
  })
}
