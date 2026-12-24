import { BLOG_PATH, BLOG_TITLE } from '~/utils/blog'

/** Пункты о магазине в шапке, окне «Каталог» и подвале: страницы из админки и «Статьи». */
export function useInfoMenu(enabled: boolean) {
  const pages = enabled ? usePagesMenu() : undefined
  const blog = enabled ? useBlogState() : undefined
  const { me } = useAuth()

  const menu = computed(() => {
    const items = (pages?.data.value ?? []).map(({ title, path }) => ({ title, path }))
    // Покупатель видит раздел после первой публикации, редактор — всегда.
    const visible = blog?.data.value?.has_articles || me.value?.can_edit_articles
    return visible ? [...items, { title: BLOG_TITLE, path: BLOG_PATH }] : items
  })

  return { menu, ready: Promise.all([pages, blog]) }
}
