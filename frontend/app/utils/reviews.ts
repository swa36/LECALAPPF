import type { components } from '../types/api.d.ts'

type Review = components['schemas']['Review']

/** Строки отзыва с подписями. Текст без подписи, если покупатель не заполнял достоинства и недостатки. */
export function reviewParts(review: Pick<Review, 'text' | 'pros' | 'cons'>) {
  return [
    { label: 'Достоинства', text: review.pros },
    { label: 'Недостатки', text: review.cons },
    { label: review.pros || review.cons ? 'Комментарий' : '', text: review.text },
  ].filter(part => part.text)
}

/** Положение ленты: какие стрелки нажимаются. Пиксель запаса — на дробную прокрутку при масштабе страницы. */
export function scrollEdges(left: number, visible: number, total: number) {
  return { start: left <= 1, end: left + visible >= total - 1 }
}
