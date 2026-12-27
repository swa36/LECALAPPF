import type { components } from '../types/api.d.ts'
import { absoluteSiteUrl } from './seo.ts'
import { SITE } from './site.ts'

type ProductDetail = components['schemas']['ProductDetail']
type LinkDetail = components['schemas']['LinkDetail']

export interface BreadcrumbItem {
  name: string
  path: string | null
}

export const homeBreadcrumb = { name: 'Главная', path: '/' } as const

function returnPolicyJsonLd(siteUrl: string) {
  return {
    '@type': 'MerchantReturnPolicy',
    applicableCountry: ['RU', 'BY', 'KZ'],
    returnPolicyCategory: 'https://schema.org/MerchantReturnFiniteReturnWindow',
    merchantReturnDays: 14,
    returnMethod: 'https://schema.org/ReturnByMail',
    returnFees: 'https://schema.org/ReturnFeesCustomerResponsibility',
    merchantReturnLink: absoluteSiteUrl('/delivery/', siteUrl),
  }
}

export function productJsonLd(detail: ProductDetail | LinkDetail, siteUrl: string) {
  // Главный адрес, а не адрес копии для другого поколения: разметка не должна спорить с canonical.
  const url = absoluteSiteUrl(detail.seo.canonical, siteUrl)
  // Google не принимает пробелы и пустые значения в sku, а в 1С пробелы встречаются: «GCS821 F».
  const sku = detail.article.trim().replace(/\s+/gu, '-')

  return {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: detail.name,
    ...(sku && { sku }),
    image: detail.images.map(image => absoluteSiteUrl(image.url, siteUrl)),
    description: detail.description.trim() || detail.seo.description,
    url,
    brand: { '@type': 'Brand', name: SITE.name },
    ...(detail.attributes.length && {
      additionalProperty: detail.attributes.map(({ name, value }) => ({ '@type': 'PropertyValue', name, value })),
    }),
    ...(detail.price !== null && detail.price > 0 && {
      offers: {
        '@type': 'Offer',
        price: detail.price,
        priceCurrency: 'RUB',
        // Остаток из 1С относится к маркетплейсам. На сайте наличие задаёт владелец.
        ...((!detail.production_time.trim() || /^в наличии$/iu.test(detail.production_time.trim()))
          && { availability: 'https://schema.org/InStock' }),
        url,
        seller: { '@type': 'Organization', name: SITE.name },
        hasMerchantReturnPolicy: returnPolicyJsonLd(siteUrl),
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

export function organizationJsonLd(siteUrl: string) {
  return {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    name: SITE.name,
    url: absoluteSiteUrl('/', siteUrl),
    logo: absoluteSiteUrl('/brand/logo.png', siteUrl),
    telephone: SITE.phoneHref.replace('tel:', ''),
    email: SITE.email,
    address: { '@type': 'PostalAddress', ...SITE.postalAddress },
    sameAs: SITE.socials.map(social => social.href),
  }
}

export function websiteJsonLd(siteUrl: string) {
  return {
    '@context': 'https://schema.org',
    '@type': 'WebSite',
    url: absoluteSiteUrl('/', siteUrl),
    name: SITE.name,
    potentialAction: {
      '@type': 'SearchAction',
      target: {
        '@type': 'EntryPoint',
        urlTemplate: absoluteSiteUrl('/search/?q={search_term_string}', siteUrl),
      },
      'query-input': 'required name=search_term_string',
    },
  }
}

/** Элементы script для useHead: по одному на документ, ключ — @type. */
export function jsonLdScripts(documents: { '@type': string }[]) {
  return documents.map(document => ({
    key: document['@type'],
    type: 'application/ld+json' as const,
    // Не даём данным закрыть тег script в исходном HTML.
    innerHTML: JSON.stringify(document).replaceAll('<', '\\u003c'),
  }))
}
