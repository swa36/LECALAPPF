import type { pageSeo } from '~/utils/seo'

export function usePageSeo(seo: () => ReturnType<typeof pageSeo> | undefined) {
  useSeoMeta({
    title: () => seo()?.title,
    description: () => seo()?.description,
    robots: () => seo()?.robots,
    ogTitle: () => seo()?.title,
    ogDescription: () => seo()?.description,
    ogUrl: () => seo()?.ogUrl,
    // Типы unhead не знают значение product, хотя Open Graph его допускает.
    ogType: () => seo()?.ogType as 'website' | undefined,
    ogImage: () => seo()?.ogImage,
    ogImageWidth: () => seo()?.ogImageWidth,
    ogImageHeight: () => seo()?.ogImageHeight,
    ogImageType: () => seo()?.ogImageType,
  })
  useHead(() => {
    const value = seo()
    return { link: value ? [{ rel: 'canonical', href: value.canonical }] : [] }
  })
}
