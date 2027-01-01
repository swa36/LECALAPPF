import type { components } from '../types/api.d.ts'
import { imageSrcset, PRODUCT_GALLERY_SIZES } from './imageVariant.ts'
import { breadcrumbJsonLd, jsonLdScripts, productJsonLd } from './jsonld.ts'

type Detail = components['schemas']['ProductDetail'] | components['schemas']['LinkDetail']

/** Текст ссылки с карточки на страницу поколения: все лекала этой машины. */
export function generationLinkLabel(vehicle: components['schemas']['ProductVehicle']): string {
  return `Все лекала для ${vehicle.make.name} ${vehicle.model.name} ${vehicle.generation.title}`.replace(/\s+/g, ' ').trim()
}

export function productBreadcrumbs(detail: Detail) {
  return [...detail.breadcrumbs, { name: detail.name, path: detail.path }]
}

export function productPageHead(detail: Detail, siteUrl: string, imageProxy = '') {
  const documents: { '@type': string }[] = []
  // Без цены Google считает разметку Product без offers/review/aggregateRating критичной ошибкой.
  if (detail.price !== null && detail.price > 0) {
    documents.push(productJsonLd(detail, siteUrl))
  }
  documents.push(breadcrumbJsonLd(productBreadcrumbs(detail), siteUrl))

  const firstImage = detail.images[0]?.url
  const srcset = firstImage ? imageSrcset(firstImage, imageProxy) : undefined
  const link = firstImage
    ? [srcset
        ? {
            rel: 'preload' as const,
            as: 'image' as const,
            imagesrcset: srcset,
            imagesizes: PRODUCT_GALLERY_SIZES,
            fetchpriority: 'high' as const,
          }
        : {
            rel: 'preload' as const,
            as: 'image' as const,
            href: firstImage,
            fetchpriority: 'high' as const,
          }]
    : []

  return { script: jsonLdScripts(documents), ...(link.length && { link }) }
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

type ProductDocument = components['schemas']['ProductDocument']

/** Вкладки полноэкранного просмотра галереи. */
export type LightboxTab = 'images' | 'videos' | 'files'

/** Файлы инструкций из API: только свои файлы из /media/, без выхода из папки. */
export function safeDocuments(documents: ProductDocument[]): ProductDocument[] {
  return documents.filter(document => document.url.startsWith('/media/') && !document.url.includes('..'))
}

/** «391 КБ», «1,2 МБ»; неизвестный размер — пустая строка. */
export function formatFileSize(bytes: number | null): string {
  if (bytes === null) return ''
  const megabytes = bytes / 1024 / 1024
  if (megabytes >= 1) return `${megabytes.toFixed(1).replace('.', ',')} МБ`
  return `${Math.max(1, Math.round(bytes / 1024))} КБ`
}

export function documentIcon(ext: string): string {
  if (ext === 'pdf') return 'mdi-file-pdf-box'
  if (ext === 'doc' || ext === 'docx') return 'mdi-file-word-box'
  return 'mdi-file-document-outline'
}

export type ProductSpec = { name: string; value: string }

/** Строки таблицы характеристик в правой колонке (как на VDF): машина, зоны, свойства из 1С. */
export function productSpecs(detail: Detail): ProductSpec[] {
  const specs: ProductSpec[] = []
  if (detail.vehicle) {
    const { make, model, generation } = detail.vehicle
    specs.push({ name: 'Автомобиль', value: `${make.name} ${model.name} ${generation.title}` })
  }
  if (detail.zones.length) {
    specs.push({ name: 'Зоны оклейки', value: detail.zones.map(zone => zone.name).join(', ') })
  }
  return specs.concat(detail.attributes.filter(attribute => attribute.value.trim()))
}

export function priceRequestMessage(detail: Pick<Detail, 'name' | 'article'>): string {
  return `Здравствуйте! Подскажите цену: ${detail.name}, артикул ${detail.article}.`
}

// Больше двух машин — список прячется в выпадающий, чтобы не отодвигать описание.
export const FITS_LIST_LIMIT = 2

export function fitsToggleLabel(count: number): string {
  const tens = count % 100
  const units = count % 10
  const word = tens >= 11 && tens <= 14 ? 'автомобилей'
    : units === 1 ? 'автомобиль'
      : units >= 2 && units <= 4 ? 'автомобиля' : 'автомобилей'
  return `${count} ${word}`
}
