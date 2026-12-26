<script setup lang="ts">
import type { components } from '~/types/api'
import { scrollEdges } from '~/utils/reviews'

defineProps<{ reviews: components['schemas']['BestReview'][] }>()

const track = ref<HTMLElement | null>(null)
const edges = ref({ start: true, end: false })
let observer: ResizeObserver | undefined

function updateEdges() {
  if (track.value) edges.value = scrollEdges(track.value.scrollLeft, track.value.clientWidth, track.value.scrollWidth)
}

function scrollPage(direction: 1 | -1) {
  // Плавность задаёт CSS: там же она отключается для тех, кто просил меньше движения.
  track.value?.scrollBy({ left: direction * track.value.clientWidth })
}

onMounted(() => {
  updateEdges()
  if (track.value && 'ResizeObserver' in window) {
    observer = new ResizeObserver(updateEdges)
    observer.observe(track.value)
  }
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <section class="home-reviews" aria-labelledby="home-reviews-title">
    <div class="home-reviews-heading">
      <h2 id="home-reviews-title">Отзывы покупателей</h2>
      <ReviewsAdminLink class="home-reviews-admin" />
      <div v-show="!(edges.start && edges.end)" class="home-reviews-arrows">
        <button type="button" aria-label="Предыдущие отзывы" :disabled="edges.start" @click="scrollPage(-1)">
          <v-icon icon="mdi-chevron-left" size="24" aria-hidden="true" />
        </button>
        <button type="button" aria-label="Следующие отзывы" :disabled="edges.end" @click="scrollPage(1)">
          <v-icon icon="mdi-chevron-right" size="24" aria-hidden="true" />
        </button>
      </div>
    </div>
    <ul ref="track" class="home-reviews-track" @scroll.passive="updateEdges">
      <li v-for="review in reviews" :key="review.id" class="home-review">
        <div class="home-review-top">
          <ReviewsStars :rating="review.rating" />
          <span class="home-review-muted">{{ review.date }}</span>
        </div>
        <p class="home-review-text">{{ review.text }}</p>
        <div class="home-review-bottom">
          <ReviewsPhotos v-if="review.photos.length" :photos="review.photos" :name="review.product.name" :limit="1" />
          <div class="home-review-about">
            <NuxtLink :to="review.product.path" class="home-review-product">{{ review.product.name }}</NuxtLink>
            <span class="home-review-muted">Отзыв с {{ review.source_name }}</span>
            <ReviewsAdminLink :review-id="review.id" />
          </div>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
/* Лента шире экрана: без этого она растянула бы сетку главной. */
.home-reviews {
  min-width: 0;
}

.home-reviews-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 40px;
  margin-bottom: 14px;
}

.home-reviews-admin {
  margin-right: auto;
}

.home-reviews-arrows {
  display: flex;
  gap: 8px;
}

.home-reviews-arrows button {
  display: grid;
  width: 40px;
  height: 40px;
  place-items: center;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-primary-darken));
  cursor: pointer;
}

.home-reviews-arrows button:hover:not(:disabled) {
  border-color: rgb(var(--v-theme-primary));
}

.home-reviews-arrows button:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary-darken));
  outline-offset: 2px;
}

.home-reviews-arrows button:disabled {
  opacity: 0.4;
  cursor: default;
}

.home-reviews-track {
  position: relative;
  display: grid;
  grid-auto-columns: calc((100% - 32px) / 3);
  grid-auto-flow: column;
  gap: 16px;
  padding: 0;
  overflow-x: auto;
  list-style: none;
  scroll-behavior: smooth;
  scroll-snap-type: x mandatory;
  scrollbar-width: none;
}

.home-reviews-track::-webkit-scrollbar {
  display: none;
}

.home-review {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 18px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
  overflow-wrap: anywhere;
  scroll-snap-align: start;
}

.home-review-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.home-review-muted {
  color: rgb(var(--v-theme-muted));
  font-size: 0.75rem;
}

.home-review-text {
  display: -webkit-box;
  overflow: hidden;
  margin-bottom: 4px;
  font-size: 0.9375rem;
  line-height: 1.5;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 5;
}

.home-review-bottom {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: auto;
}

.home-review-about {
  display: grid;
  gap: 6px;
  min-width: 0;
}

.home-review-product {
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.4;
  text-decoration: none;
}

.home-review-product:hover,
.home-review-product:focus-visible {
  text-decoration: underline;
}

@media (max-width: 860px) {
  .home-reviews-track {
    grid-auto-columns: calc((100% - 16px) / 2);
  }
}

/* На телефоне выглядывает край следующего отзыва: видно, что ленту можно листать. */
@media (max-width: 540px) {
  .home-reviews-track {
    grid-auto-columns: 86%;
    gap: 10px;
  }

  .home-review {
    padding: 14px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .home-reviews-track {
    scroll-behavior: auto;
  }
}
</style>
