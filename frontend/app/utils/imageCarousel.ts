/** Минимальный сдвиг пальца, после которого свайп листает фото. */
export const SWIPE_THRESHOLD = 30

function clampIndex(index: number, count: number): number {
  return Math.min(Math.max(index, 0), Math.max(count - 1, 0))
}

/** Курсор над фото карточки: ширина делится на равные полосы, по полосе на фото (как на newVDF). */
export function hoverImageIndex(offsetX: number, width: number, count: number): number {
  if (width <= 0 || count <= 0) return 0
  return clampIndex(Math.floor(offsetX / (width / count)), count)
}

/** delta — насколько палец сдвинулся влево (начало минус конец). */
export function swipeImageIndex(current: number, delta: number, count: number): number {
  if (Math.abs(delta) < SWIPE_THRESHOLD) return current
  return clampIndex(current + (delta > 0 ? 1 : -1), count)
}

export function stepImageIndex(current: number, direction: -1 | 1, count: number): number {
  return clampIndex(current + direction, count)
}
