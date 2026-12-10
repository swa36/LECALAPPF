export interface SeoFields {
  title: string
  description: string
  canonical: string
  noindex?: boolean
}

export function absoluteSiteUrl(path: string, siteUrl: string): string {
  return siteUrl.replace(/\/+$/, '') + path
}

export function paginatedCanonical(path: string, page: number): string {
  if (page === 1) return path
  return path.split('?', 1)[0] + '?page=' + page
}

export const DEFAULT_OG_IMAGE = '/og-default.jpg'

export function pageSeo(
  seo: SeoFields & { image?: string | null },
  siteUrl: string,
  ogType: 'website' | 'product' = 'website',
) {
  const canonical = absoluteSiteUrl(seo.canonical, siteUrl)

  return {
    title: seo.title,
    description: seo.description,
    canonical,
    robots: seo.noindex ? 'noindex, follow' : 'index, follow',
    ogUrl: canonical,
    ogType,
    ogImage: absoluteSiteUrl(seo.image || DEFAULT_OG_IMAGE, siteUrl),
    ogImageWidth: 1200,
    ogImageHeight: 630,
    ogImageType: 'image/jpeg' as const,
  }
}
