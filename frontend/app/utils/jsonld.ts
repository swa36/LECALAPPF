import type { components } from '../types/api.d.ts'
import { absoluteSiteUrl } from './seo.ts'

type ProductDetail = components['schemas']['ProductDetail']
type LinkDetail = components['schemas']['LinkDetail']

export interface BreadcrumbItem {
  name: string
  path: string | null
}

export const homeBreadcrumb = { name: 'Главная', path: '/' } as const

export function productJsonLd(detail: ProductDetail | LinkDetail, siteUrl: string) {
  const url = absoluteSiteUrl(detail.path, siteUrl)

  return {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: detail.name,
    sku: detail.article,
    image: detail.images.map(image => absoluteSiteUrl(image.url, siteUrl)),
    description: detail.description,
    url,
    ...(detail.price !== null && {
      offers: {
        '@type': 'Offer',
        price: detail.price,
        priceCurrency: 'RUB',
        availability: 'https://schema.org/InStock',
        url,
      },
    }),
  }
}

export function breadcrumbJsonLd(crumbs: BreadcrumbItem[], siteUrl: string) {
  const linkedCrumbs = [homeBreadcrumb, ...crumbs]
    .filter((crumb): crumb is { name: string, path: string } => crumb.path !== null)

  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: linkedCrumbs.map(({ name, path }, index) => ({
      '@type': 'ListItem',
      position: index + 1,
      name,
      item: absoluteSiteUrl(path, siteUrl),
    })),
  }
}
