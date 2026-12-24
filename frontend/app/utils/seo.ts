export interface SeoFields {
  title: string
  description: string
  canonical: string
  noindex?: boolean
}

export type OgType = 'website' | 'product' | 'article'

export function absoluteSiteUrl(path: string, siteUrl: string): string {
  return siteUrl.replace(/\/+$/, '') + path
}

export function paginatedCanonical(path: string, page: number): string {
  if (page === 1) return path
  return path.split('?', 1)[0] + '?page=' + page
}

/** Страницы 2+ списка: свой canonical, title и description, иначе у поисковика дубли. */
export function paginatedSeo<T extends SeoFields>(seo: T, page: number): T {
  if (page === 1) return seo
  return {
    ...seo,
    canonical: paginatedCanonical(seo.canonical, page),
    title: `${seo.title} — страница ${page}`,
    description: `Страница ${page}. ${seo.description}`,
  }
}

export const DEFAULT_OG_IMAGE = '/og-default.jpg'

export function pageSeo(
  seo: SeoFields & { image?: string | null },
  siteUrl: string,
  ogType: OgType = 'website',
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
