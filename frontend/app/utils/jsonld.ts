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

function shippingDetailsJsonLd() {
  return {
    '@type': 'OfferShippingDetails',
    // Тариф для стандартной посылки до 5 кг (в GMC настроен единый порог 500 RUB для RU/BY/KZ).
    shippingRate: {
      '@type': 'MonetaryAmount',
      value: 500,
      currency: 'RUB',
    },
    shippingDestination: {
      '@type': 'DefinedRegion',
      addressCountry: ['RU', 'BY', 'KZ'],
    },
    deliveryTime: {
      '@type': 'ShippingDeliveryTime',
      handlingTime: { '@type': 'QuantitativeValue', minValue: 0, maxValue: 2, unitCode: 'DAY' },
      transitTime: { '@type': 'QuantitativeValue', minValue: 2, maxValue: 7, unitCode: 'DAY' },
    },
  }
}

function reviewBody(review: components['schemas']['Review']): string {
  return [
    review.text.trim(),
    review.pros.trim() ? `Достоинства: ${review.pros.trim()}` : '',
    review.cons.trim() ? `Недостатки: ${review.cons.trim()}` : '',
  ].filter(Boolean).join('\n')
}

function productReviewsJsonLd(reviews: components['schemas']['Review'][] | undefined) {
  const valid = (reviews ?? []).filter(review => review.rating >= 1 && review.rating <= 5)
  if (!valid.length) return {}

  const sum = valid.reduce((total, review) => total + review.rating, 0)
  return {
    aggregateRating: {
      '@type': 'AggregateRating',
      ratingValue: Number((sum / valid.length).toFixed(1)),
      reviewCount: valid.length,
      bestRating: 5,
      worstRating: 1,
    },
    review: valid.slice(0, 10).map((review) => {
      const body = reviewBody(review)
      return {
        '@type': 'Review',
        author: { '@type': 'Person', name: review.source_name.trim() || 'Покупатель' },
        ...(review.date && { datePublished: review.date }),
        reviewRating: {
          '@type': 'Rating',
          ratingValue: review.rating,
          bestRating: 5,
          worstRating: 1,
        },
        ...(body && { reviewBody: body }),
      }
    }),
  }
}

export function productJsonLd(detail: ProductDetail | LinkDetail, siteUrl: string) {
  // Главный адрес, а не адрес копии для другого поколения: разметка не должна спорить с canonical.
  const url = absoluteSiteUrl(detail.seo.canonical, siteUrl)
  // Google не принимает пробелы, пустые значения и sku длиннее 50 символов; в 1С пробелы встречаются: «GCS821 F».
  const sku = detail.article.trim().replace(/\s+/gu, '-').slice(0, 50)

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
    ...productReviewsJsonLd(detail.reviews),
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
        shippingDetails: shippingDetailsJsonLd(),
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
    '@type': 'AutoPartsStore',
    name: SITE.name,
    url: absoluteSiteUrl('/', siteUrl),
    logo: absoluteSiteUrl('/brand/logo.png', siteUrl),
    telephone: SITE.phoneHref.replace('tel:', ''),
    email: SITE.email,
    address: { '@type': 'PostalAddress', ...SITE.postalAddress },
    openingHoursSpecification: [{
      '@type': 'OpeningHoursSpecification',
      dayOfWeek: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'],
      opens: '09:00',
      closes: '18:00',
    }],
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
