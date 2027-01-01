<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import { useCategoriesRoots } from '~/composables/useCategoriesRoots'
import { usePageSeo } from '~/composables/usePageSeo'
import { jsonLdScripts, organizationJsonLd, websiteJsonLd } from '~/utils/jsonld'
import { useStorefrontApi } from '~/composables/useStorefrontApi'
import type { components } from '~/types/api'
import { formatCount } from '~/utils/format'
import { defaultBannerSubtitle, firstParagraphText, homeSectionData, newProductsQuery } from '~/utils/home'
import { pageSeo } from '~/utils/seo'

type Home = components['schemas']['Home']
type PageDetail = components['schemas']['PageDetail']
type ProductList = components['schemas']['ProductList']
type BestReview = components['schemas']['BestReview']

const makeLimit = 20
const heading = 'Лекала из полиуретановой плёнки'
const benefits = [
  { icon: 'mdi-content-cut', title: 'Точный крой', text: 'Лекала по оцифровке кузова' },
  { icon: 'mdi-truck-outline', title: 'Доставка по России', text: 'СДЭК: до двери или до пункта выдачи' },
  { icon: 'mdi-credit-card-outline', title: 'Оплата онлайн или счёт', text: 'Картой или по счёту для юрлиц' },
  { icon: 'mdi-percent-outline', title: 'Опт для студий', text: 'Цены для детейлинг-центров' },
]

const api = useStorefrontApi()
const homeRequest = useApiPage<Home>('home', '/api/v1/home/')
const categoryRequest = useCategoriesRoots()
const blogRequest = useBlogState()
const newProductsRequest = useAsyncData('home-new-products', () => {
  return api.get<ProductList>('/api/v1/products/', newProductsQuery(1))
})
const reviewsRequest = useAsyncData('home-reviews', () => api.get<BestReview[]>('/api/v1/reviews/best/'))
const aboutRequest = useAsyncData('home-about', async () => {
  const { content } = await api.get<PageDetail>('/api/v1/pages/home/')
  return { content }
})

const needsCategories = !categoryRequest.data.value && (!import.meta.server || !categoryRequest.error.value)
const [home] = await Promise.all([
  homeRequest,
  newProductsRequest,
  reviewsRequest,
  aboutRequest,
  blogRequest,
  needsCategories ? categoryRequest.execute() : undefined,
])

const categories = computed(() => homeSectionData(categoryRequest.data.value, categoryRequest.error.value))
const newProducts = computed(() => homeSectionData(newProductsRequest.data.value, newProductsRequest.error.value))
const reviews = computed(() => homeSectionData(reviewsRequest.data.value, reviewsRequest.error.value))
const about = computed(() => homeSectionData(aboutRequest.data.value, aboutRequest.error.value)?.content.trim() ?? '')
const makeCount = computed(() => home.value?.makes.length ?? 0)
const showMakesLabel = computed(() => {
  const count = formatCount(makeCount.value, { one: 'марку', few: 'марки', many: 'марок' })
  return makeCount.value === 1 ? 'Показать ' + count : 'Показать все ' + count
})

const { public: { siteUrl } } = useRuntimeConfig()
usePageSeo(() => pageSeo({
  title: 'Готовые лекала PPF для авто и мото',
  description: firstParagraphText(about.value) || defaultBannerSubtitle,
  canonical: '/',
}, siteUrl))
const firstBannerImage = computed(() => home.value?.banners[0]?.image || '/interior-banner.webp')
useHead(() => ({
  link: firstBannerImage.value
    ? [{ rel: 'preload', as: 'image', href: firstBannerImage.value, fetchpriority: 'high' }]
    : [],
  script: jsonLdScripts([organizationJsonLd(siteUrl), websiteJsonLd(siteUrl)]),
}))

function categoryIcon(name: string) {
  const label = name.toLocaleLowerCase('ru-RU')
  if (label.includes('мото')) return 'mdi-motorbike'
  if (label.includes('экран')) return 'mdi-monitor'
  if (label.includes('авто')) return 'mdi-car-side'
  return 'mdi-layers-outline'
}
</script>

<template>
  <div v-if="home" class="home">
    <BannerCarousel :banners="home.banners" :heading="heading" />

    <section class="finder" aria-labelledby="finder-title">
      <div class="finder-heading">
        <h2 id="finder-title">Подбор по автомобилю</h2>
        <ol class="finder-steps" aria-label="Шаги подбора">
          <li aria-current="step">1. Марка</li>
          <li>2. Модель</li>
          <li>3. Поколение</li>
        </ol>
      </div>
      <MakeTiles v-if="makeCount" :makes="home.makes" :limit="makeLimit" />
      <p v-else class="muted">Марки пока не добавлены.</p>
      <div v-if="makeCount" class="finder-more">
        <NuxtLink to="/cars/">
          {{ showMakesLabel }}
          <v-icon icon="mdi-chevron-right" size="18" aria-hidden="true" />
        </NuxtLink>
      </div>
    </section>

    <ReviewsHomeCarousel v-if="reviews?.length" :reviews="reviews" />

    <NewProducts v-if="newProducts?.results.length" :initial="newProducts" />

    <BlogHomeTile v-if="blogRequest.data.value?.latest" :article="blogRequest.data.value.latest" />

    <section v-if="categories?.length" aria-labelledby="home-catalog-title">
      <h2 id="home-catalog-title">Каталог</h2>
      <ul class="category-grid">
        <li v-for="category in categories" :key="category.path">
          <NuxtLink :to="category.path" class="category-tile">
            <div>
              <strong>{{ category.name }}</strong>
              <p class="muted">
                {{ formatCount(category.count, { one: 'товар', few: 'товара', many: 'товаров' }) }}
              </p>
            </div>
            <v-icon :icon="categoryIcon(category.name)" size="44" class="category-icon" aria-hidden="true" />
          </NuxtLink>
        </li>
      </ul>
    </section>

    <ul class="benefits" aria-label="Преимущества магазина">
      <li v-for="benefit in benefits" :key="benefit.title">
        <v-icon :icon="benefit.icon" size="24" class="benefit-icon" aria-hidden="true" />
        <strong>{{ benefit.title }}</strong>
        <p class="muted">{{ benefit.text }}</p>
      </li>
    </ul>

    <section v-if="about" aria-labelledby="home-about-title">
      <h2 id="home-about-title">О магазине</h2>
      <div class="storefront-prose home-about" v-html="about" />
    </section>
  </div>
</template>

<style scoped>
.home {
  display: grid;
  gap: 28px;
}

.home h2,
.home :deep(#home-new-products-title),
.home :deep(#home-reviews-title) {
  margin-bottom: 14px;
  font-size: clamp(1.125rem, 3vw, 1.375rem);
  font-weight: 700;
  line-height: 1.3;
}

/* Отступ у заголовка отзывов задаёт его строка со стрелками. */
.home :deep(#home-reviews-title) {
  margin-bottom: 0;
}

.muted {
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}

.finder {
  padding: clamp(14px, 2vw, 22px);
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
  box-shadow: 0 1px 4px #0000000a;
}

.finder-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 14px;
  margin-bottom: 16px;
}

.finder-heading h2 {
  margin: 0;
}

.finder-steps {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 0;
  list-style: none;
  font-size: 0.8125rem;
}

.finder-steps li {
  padding: 5px 10px;
  border-radius: 20px;
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-muted));
}

.finder-steps [aria-current='step'] {
  background: rgb(var(--v-theme-primary));
  color: rgb(var(--v-theme-on-primary));
  font-weight: 600;
}

.finder-more {
  display: flex;
  justify-content: center;
  margin-top: 12px;
}

.finder-more a {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 44px;
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.875rem;
  font-weight: 700;
  text-decoration: none;
}

.finder-more a:hover,
.finder-more a:focus-visible {
  text-decoration: underline;
}

.category-grid,
.benefits {
  display: grid;
  gap: 16px;
  padding: 0;
  list-style: none;
}

.category-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.category-tile {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  height: 100%;
  min-height: 130px;
  padding: 20px;
  border: 2px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  text-decoration: none;
  overflow-wrap: anywhere;
}

.category-tile:hover,
.category-tile:focus-visible {
  border-color: rgb(var(--v-theme-primary));
}

.category-tile strong {
  display: block;
  margin-bottom: 4px;
  font-size: 1.0625rem;
  line-height: 1.3;
}

.category-icon,
.benefit-icon {
  color: rgb(var(--v-theme-primary-darken));
}

.category-icon {
  flex-shrink: 0;
}

.benefits {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.benefits li {
  padding: 18px;
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
}

.benefits strong {
  display: block;
  margin: 6px 0 4px;
  line-height: 1.35;
}

.home-about {
  column-count: 2;
  column-gap: 32px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}

@media (max-width: 860px) {
  .category-grid,
  .benefits {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 540px) {
  .category-grid {
    grid-template-columns: 1fr;
  }

  .category-grid,
  .benefits {
    gap: 10px;
  }

  .category-tile {
    align-items: center;
    min-height: 100px;
    padding: 16px;
  }

  .benefits li {
    padding: 14px;
  }

  .home-about {
    column-count: 1;
  }
}
</style>
