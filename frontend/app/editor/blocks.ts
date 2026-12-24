// Перевод блоков между форматом сервера и Editor.js: сервер хранит простой список строк и id,
// а инструментам редактора нужны вложенные пункты, готовые фото и карточки товаров.
import type { ArticleLinks, BlogImage, BlogItem, StoredBlock } from './types.ts'

type Data = StoredBlock['data']
type Converters = Record<string, (data: Data) => Data>
type ListItem = string | { content?: string, items?: ListItem[] }

const ENTITIES: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'", nbsp: ' ' }

/** innerHTML подзаголовка → обычный текст. */
export function htmlToText(html: unknown): string {
  return String(html || '')
    .replace(/<br\s*\/?>/gi, ' ')
    .replace(/<[^>]*>/g, '')
    .replace(/&(amp|lt|gt|quot|#39|nbsp);/g, (_, name: string) => ENTITIES[name]!)
    .replace(/\s+/g, ' ')
    .trim()
}

function textToHtml(text: unknown): string {
  return String(text || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

// Вложенных списков на сайте нет: пункты идут подряд.
function flatten(items: ListItem[] = []): string[] {
  return items.flatMap(item => typeof item === 'string' ? [item] : [item.content || '', ...flatten(item.items)])
}

function convert(blocks: StoredBlock[], converters: Converters): StoredBlock[] {
  return blocks.map(({ id, type, data }) => ({ id, type, data: converters[type]?.(data) ?? data }))
}

export function toEditor(blocks: StoredBlock[], photos: BlogImage[] = [], items: BlogItem[] = []): StoredBlock[] {
  return convert(blocks, {
    header: ({ text, level }) => ({ text: textToHtml(text), level }),
    list: ({ style, items: rows, start }) => ({
      style,
      meta: style === 'ordered' ? { start: start || 1, counterType: 'numeric' } : {},
      items: rows.map((content: string) => ({ content, meta: {}, items: [] })),
    }),
    photo: data => ({ ...data, image: photos.find(photo => photo.id === data.image) }),
    product: data => ({ ...(items.find(item => item.id === data.id) ?? data) }),
  })
}

export function fromEditor(blocks: StoredBlock[]): StoredBlock[] {
  return convert(blocks, {
    header: ({ text, level }) => ({ text: htmlToText(text), level }),
    list: ({ style, items, meta }) => ({
      style: style === 'ordered' ? 'ordered' : 'unordered',
      items: flatten(items).filter(item => htmlToText(item)),
      ...(style === 'ordered' && meta?.start > 1 ? { start: meta.start } : {}),
    }),
    photo: ({ image, caption }) => ({ image: image?.id, caption }),
    product: ({ id }) => ({ id }),
  })
}

/** Привязки для подсчёта карточек: товар, вставленный в текст, считается выбранным. */
export function coverageLinks(links: ArticleLinks, blocks: StoredBlock[]): ArticleLinks {
  const inText = blocks.filter(block => block.type === 'product').map(block => block.data.id as number)
  return { ...links, products: [...new Set([...links.products, ...inText])] }
}
