import type { components } from '../../app/types/api.d.ts'
import { pageErrorTitles } from '../../app/utils/apiError.ts'
import { absoluteSiteUrl } from '../../app/utils/seo.ts'

export function resolveSiteUrl(configured: string, requestOrigin: string, dev: boolean): string | null {
  return configured.trim() || (dev ? requestOrigin : null)
}

export function requireSiteUrl(configured: string, event: Parameters<typeof getRequestURL>[0]): string {
  const siteUrl = resolveSiteUrl(configured, import.meta.dev ? getRequestURL(event).origin : '', import.meta.dev)
  if (siteUrl) return siteUrl

  console.error('Для выдачи sitemap.xml и robots.txt задайте NUXT_PUBLIC_SITE_URL.')
  throw createError({ statusCode: 503, message: pageErrorTitles[503] })
}

function escapeXml(value: string): string {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&apos;')
}

type SitemapEntry = { path: string, lastmod: string | null }

const blockedBots = [
  'AhrefsBot', 'SemrushBot', 'DotBot', 'MJ12bot', 'DataForSeoBot',
  'SERankingBacklinksBot', 'keys-so-bot', 'PetalBot', 'Bytespider',
  'meta-externalagent', 'meta-webindexer', 'Baiduspider', 'ElevenlabsCrawler', 'Reflectionbot', 'SashaLabBot',
  'VelenPublicWebCrawler', 'ShapBot', 'CogBot',
]

const closedPaths = [
  '/api/', '/search/', '/cart/', '/checkout/', '/pay/', '/account/', '/login/', '/register/', '/password-reset/',
  '/blog/editor/',
]

export function buildSitemapXml(data: components['schemas']['Sitemap'], siteUrl: string): string {
  const toEntry = (item: string | SitemapEntry): SitemapEntry => typeof item === 'string' ? { path: item, lastmod: null } : item
  const entries = new Map<string, string | null>()
  for (const item of [
    '/', '/cars/', '/catalog/',
    ...data.categories, ...data.cars, ...data.links, ...data.products, ...data.pages, ...data.articles,
  ]) {
    const { path, lastmod } = toEntry(item)
    const known = entries.get(path)
    if (known === undefined || (lastmod && (!known || lastmod > known))) entries.set(path, lastmod)
  }

  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ...Array.from(entries, ([path, lastmod]) =>
      `  <url><loc>${escapeXml(absoluteSiteUrl(path, siteUrl))}</loc>${lastmod ? `<lastmod>${escapeXml(lastmod)}</lastmod>` : ''}</url>`),
    '</urlset>',
    '',
  ].join('\n')
}

const yandexCleanParams = [
  'utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term',
  'yclid', 'ysclid', 'ymclid', 'gclid', 'fbclid', '_openstat', 'etext',
  'ordering', 'zone',
  'PAGEN_1', 'PAGEN_2', 'sort', 'order', 'display', 'linerow',
]

export function buildRobots(siteUrl: string): string {
  return [
    ...blockedBots.map(bot => `User-agent: ${bot}`),
    'Disallow: /',
    '',
    'User-agent: Yandex',
    ...closedPaths.map(path => `Disallow: ${path}`),
    `Clean-param: ${yandexCleanParams.join('&')} /`,
    '',
    'User-agent: *',
    ...closedPaths.map(path => `Disallow: ${path}`),
    '',
    `Sitemap: ${absoluteSiteUrl('/sitemap.xml', siteUrl)}`,
    '',
  ].join('\n')
}
