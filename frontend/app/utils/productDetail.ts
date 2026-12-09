import type { components } from '../types/api.d.ts'
import { breadcrumbJsonLd, productJsonLd } from './jsonld.ts'
import { absoluteSiteUrl } from './seo.ts'

type Detail = components['schemas']['ProductDetail'] | components['schemas']['LinkDetail']

export function productBreadcrumbs(detail: Detail) {
  return [...detail.breadcrumbs, { name: detail.name, path: detail.path }]
}

export function productPageHead(detail: Detail, siteUrl: string) {
  const firstImage = detail.images[0]
  const documents = [
    productJsonLd(detail, siteUrl),
    breadcrumbJsonLd(productBreadcrumbs(detail), siteUrl),
  ]

  return {
    meta: firstImage ? [{ property: 'og:image', content: absoluteSiteUrl(firstImage.url, siteUrl) }] : [],
    script: documents.map(document => ({
      key: document['@type'],
      type: 'application/ld+json' as const,
      // Не даём данным товара закрыть тег script в исходном HTML.
      innerHTML: JSON.stringify(document).replaceAll('<', '\\u003c'),
    })),
  }
}

export function videoInstructionUrl(value: string | null): string | undefined {
  if (!value) return

  try {
    const url = new URL(value)
    if (url.protocol === 'https:' || url.protocol === 'http:') return url.href
  } catch {
    return undefined
  }
}
