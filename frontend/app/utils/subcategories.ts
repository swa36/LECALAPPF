import type { components } from '~/types/api'

type CategorySummary = components['schemas']['CategorySummary']

export const SUBCATEGORIES_COLLAPSED_LIMIT = 20

const CYRILLIC_START = /^[А-ЯЁа-яё]/

/** Как на newVDF: сначала латиница (и цифры), затем кириллица, внутри групп — по алфавиту. */
export function sortSubcategories(children: CategorySummary[]): CategorySummary[] {
  return [...children].sort((a, b) => {
    const groupA = CYRILLIC_START.test(a.name) ? 1 : 0
    const groupB = CYRILLIC_START.test(b.name) ? 1 : 0
    if (groupA !== groupB) return groupA - groupB
    return a.name.localeCompare(b.name, groupA ? 'ru' : 'en', { sensitivity: 'base', numeric: true })
  })
}

/** Свёрнутые ссылки остаются в разметке (их видят поисковики), их только прячут. */
export function subcategoryHidden(index: number, expanded: boolean): boolean {
  return !expanded && index >= SUBCATEGORIES_COLLAPSED_LIMIT
}

export function needsSubcategoriesToggle(count: number): boolean {
  return count > SUBCATEGORIES_COLLAPSED_LIMIT
}
