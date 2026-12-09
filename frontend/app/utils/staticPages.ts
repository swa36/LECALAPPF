export const TOP_LEVEL_PAGES: readonly string[] = [
  'delivery', 'payment', 'about', 'contact', 'wholesale', 'rules', 'policy',
]

export function isTopLevelPage(slug: string): boolean {
  return TOP_LEVEL_PAGES.includes(slug)
}

export function staticPagePath(slug: string): string {
  return isTopLevelPage(slug) ? `/${slug}/` : `/info/${slug}/`
}
