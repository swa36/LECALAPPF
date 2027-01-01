// Уменьшенные WebP фото через imgproxy: /media/img/A/1.jpg → /thumb/card/img/A/1.jpg.
// Пресеты (размеры) — в deploy/docker-compose.yml, сервис imgproxy; nginx — /thumb/.
export type ImagePreset = 'thumb' | 'card' | 'large'

export const PRODUCT_GALLERY_SIZES = '(max-width: 767px) 320px, 800px'

const MEDIA_IMAGE = /^(?:https?:\/\/[^/]+)?\/media\/(.+\.(?:jpe?g|png|webp))$/i

/** Адрес уменьшенной копии; без прокси (локальная разработка) и для не-фото — исходный адрес. */
export function imageVariant(url: string, preset: ImagePreset, proxy: string): string {
  if (!proxy || !url) return url
  const path = MEDIA_IMAGE.exec(url)?.[1]
  return path ? `${proxy.replace(/\/$/, '')}/${preset}/${path}` : url
}

/** Адаптивный srcset для главного фото товара: на телефоне 640w (card), на ПК 1600w (large). */
export function imageSrcset(url: string, proxy: string): string | undefined {
  const card = imageVariant(url, 'card', proxy)
  if (!card || card === url) return undefined
  const large = imageVariant(url, 'large', proxy)
  return `${card} 640w, ${large} 1600w`
}
