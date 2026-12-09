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

type Video = components['schemas']['ProductVideo']

const EMBED_HOSTS = new Set(['rutube.ru', 'vkvideo.ru', 'www.youtube-nocookie.com'])

function parsedUrl(value: string | null): URL | undefined {
  if (!value) return
  try {
    return new URL(value)
  } catch {
    return undefined
  }
}

/** Видео из API ещё раз проверяются перед тем, как попасть в iframe, video или ссылку. */
export function playableVideos(videos: Video[]): Video[] {
  return videos.filter((video) => {
    if (video.kind === 'embed') {
      const src = parsedUrl(video.src)
      return src?.protocol === 'https:' && EMBED_HOSTS.has(src.hostname)
    }
    if (video.kind === 'file') {
      return !!video.src && video.src.startsWith('/media/') && !video.src.includes('..')
    }
    const url = parsedUrl(video.url)
    return url?.protocol === 'https:' || url?.protocol === 'http:'
  })
}
