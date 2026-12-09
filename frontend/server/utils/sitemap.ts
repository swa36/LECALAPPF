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

export function buildSitemapXml(data: components['schemas']['Sitemap'], siteUrl: string): string {
  const paths = new Set([
    '/', '/cars/', '/catalog/',
    ...data.categories, ...data.cars, ...data.links, ...data.products, ...data.pages,
  ])

  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ...Array.from(paths, path => `  <url><loc>${escapeXml(absoluteSiteUrl(path, siteUrl))}</loc></url>`),
    '</urlset>',
    '',
  ].join('\n')
}

export function buildRobots(siteUrl: string): string {
  return [
    'User-agent: *',
    'Disallow: /search/',
    'Disallow: /api/',
    `Sitemap: ${absoluteSiteUrl('/sitemap.xml', siteUrl)}`,
    '',
  ].join('\n')
}
