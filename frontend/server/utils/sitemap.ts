import type { components } from '../../app/types/api.d.ts'
import { absoluteSiteUrl } from '../../app/utils/seo.ts'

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
