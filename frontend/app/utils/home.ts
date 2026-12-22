export const defaultBannerSubtitle = 'Готовые лекала PPF под вашу машину: вырезаны по точному шаблону, клеятся без ножа на кузове.'
export const NEW_PRODUCTS_PAGE_SIZE = 12

/** Новинки на главной: без «Цена по запросу» — такой товар нельзя положить в корзину. */
export function newProductsQuery(page: number) {
  return { ordering: 'new' as const, with_price: 1, page, page_size: NEW_PRODUCTS_PAGE_SIZE }
}

export function homeSectionData<T>(data: T, error: unknown): T | undefined {
  return error ? undefined : data
}

const entities = new Map(Object.entries({
  amp: '&',
  apos: "'",
  gt: '>',
  hellip: '…',
  laquo: '«',
  ldquo: '“',
  lt: '<',
  mdash: '—',
  nbsp: ' ',
  ndash: '–',
  quot: '"',
  raquo: '»',
  rdquo: '”',
}))

function decodeEntity(entity: string, value: string): string {
  if (!value.startsWith('#')) return entities.get(value) ?? entity

  const hex = value[1]?.toLowerCase() === 'x'
  const point = Number.parseInt(value.slice(hex ? 2 : 1), hex ? 16 : 10)
  if (point === 0 || point > 0x10ffff || (point >= 0xd800 && point <= 0xdfff)) return '\uFFFD'
  return String.fromCodePoint(point)
}

export function firstParagraphText(html: string): string {
  const visibleHtml = html.replace(/<!--[\s\S]*?-->|<(script|style|template)\b[^>]*>[\s\S]*?<\/\1\s*>/gi, '')

  for (const [, paragraph = ''] of visibleHtml.matchAll(/<p(?=[\s>])[^>]*>([\s\S]*?)(?=<\/p\s*>|<p(?=[\s>])|$)/gi)) {
    const text = paragraph
      .replace(/<br\b[^>]*>/gi, ' ')
      .replace(/<(?:[^<>"']|"[^"]*"|'[^']*')+>/g, '')
      .replace(/&(#(?:[xX][\da-fA-F]+|\d+)|[a-zA-Z]+);/g, decodeEntity)
      .replace(/\s+/g, ' ')
      .trim()

    if (text) return text
  }

  return ''
}
