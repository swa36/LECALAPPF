import type { components } from '../types/api.d.ts'
import { absoluteSiteUrl } from './seo.ts'
import { SITE } from './site.ts'

type Schemas = components['schemas']
export type BlogBlock = Schemas['BlogBlock']
export type BlogCard = Schemas['BlogCard']
export type BlogArticle = Schemas['BlogArticle']

export const BLOG_PATH = '/blog/'
export const BLOG_TITLE = 'Статьи'
export const blogEditorPath = (id: number) => `${BLOG_PATH}editor/${id}/`

const LABEL_LIMIT = 2

function shorten(names: string[]): string {
  const rest = names.length - LABEL_LIMIT
  return names.slice(0, LABEL_LIMIT).join(', ') + (rest > 0 ? ` и ещё ${rest}` : '')
}

/** «BMW, Haval · Фары и фонари»; статья без машин — про все марки. */
export function articleLabel({ cars, kinds }: Pick<BlogCard, 'cars' | 'kinds'>): string {
  return [shorten(cars) || 'Все марки', shorten(kinds)].filter(Boolean).join(' · ')
}

// Пояс задан явно: сервер в Docker живёт по UTC и показал бы другой день.
const dates = new Intl.DateTimeFormat('ru-RU', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Europe/Moscow',
})

export function articleDate(value: string | null): string {
  return value ? dates.format(new Date(value)).replace(/\s*г\.$/u, '') : ''
}

export const sectionId = (block: BlogBlock) => `section-${block.id}`

const TOC_MIN = 3

/** Содержание по крупным заголовкам; у короткой статьи его нет. */
export function tableOfContents(blocks: BlogBlock[]) {
  const items = blocks
    .filter(block => block.type === 'header' && block.level !== 3)
    .map(block => ({ id: sectionId(block), text: block.text ?? '' }))
  return items.length >= TOC_MIN ? items : []
}

export type FeedFilter = { make?: string, category?: string }

export function feedFilter(query: Record<string, unknown>): FeedFilter {
  const slug = (value: unknown) => typeof value === 'string' && /^[a-z0-9-]+$/.test(value) ? value : undefined
  return { make: slug(query.make), category: slug(query.category) }
}

/** Повторный клик по выбранной кнопке снимает фильтр. */
export function toggleFilter(current: FeedFilter, key: keyof FeedFilter, slug: string): Record<string, string> {
  const next = { ...current, [key]: current[key] === slug ? undefined : slug }
  return Object.fromEntries(Object.entries(next).filter((entry): entry is [string, string] => Boolean(entry[1])))
}

/** Для блока в карточке товара: /cars/bmw/x5/g05/ → bmw/x5/g05. */
export function carFromPath(path: string | undefined): string | undefined {
  return path?.match(/^\/cars\/([^/]+\/[^/]+\/[^/]+)\/$/)?.[1]
}

export function articleJsonLd(article: BlogArticle, siteUrl: string) {
  const url = absoluteSiteUrl(article.seo.canonical, siteUrl)
  const publisher = {
    '@type': 'Organization',
    name: SITE.name,
    url: absoluteSiteUrl('/', siteUrl),
    logo: { '@type': 'ImageObject', url: absoluteSiteUrl('/brand/logo.png', siteUrl) },
  }

  return {
    '@context': 'https://schema.org',
    '@type': 'BlogPosting',
    headline: article.title,
    description: article.seo.description,
    ...(article.cover && { image: [absoluteSiteUrl(article.cover.url, siteUrl)] }),
    datePublished: article.published_at,
    dateModified: article.modified_at,
    mainEntityOfPage: url,
    url,
    author: publisher,
    publisher,
  }
}
