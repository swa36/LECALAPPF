<script setup lang="ts">
import type { components } from '~/types/api'
import { reviewParts } from '~/utils/reviews'

const props = defineProps<{ name: string; description: string; reviews: components['schemas']['Review'][] }>()

const id = useId()
// Без описания вкладки не нужны: остаётся один раздел.
const tabbed = computed(() => !!props.description && props.reviews.length > 0)
const tab = ref<'description' | 'reviews'>('description')
const shown = (name: 'description' | 'reviews') => !tabbed.value || tab.value === name
</script>

<template>
  <section v-if="description || reviews.length" class="product-about" :aria-labelledby="tabbed ? undefined : `${id}-title`">
    <v-tabs v-if="tabbed" v-model="tab" color="primary-darken" class="about-tabs" aria-label="О товаре">
      <v-tab :id="`${id}-tab-description`" value="description" :aria-controls="`${id}-description`">Описание</v-tab>
      <v-tab :id="`${id}-tab-reviews`" value="reviews" :aria-controls="`${id}-reviews`">Отзывы ({{ reviews.length }})</v-tab>
    </v-tabs>
    <h2 v-else :id="`${id}-title`">{{ description ? 'Описание' : `Отзывы (${reviews.length})` }}</h2>

    <!-- Обе вкладки всегда в разметке: их видят поисковики. -->
    <div
      v-if="description"
      v-show="shown('description')"
      :id="`${id}-description`"
      :role="tabbed ? 'tabpanel' : undefined"
      :aria-labelledby="tabbed ? `${id}-tab-description` : undefined"
    >
      <p class="product-description">{{ description }}</p>
    </div>

    <div
      v-if="reviews.length"
      v-show="shown('reviews')"
      :id="`${id}-reviews`"
      :role="tabbed ? 'tabpanel' : undefined"
      :aria-labelledby="tabbed ? `${id}-tab-reviews` : undefined"
    >
      <div class="reviews-note">
        <span>Показаны отзывы с оценкой 4 и 5</span>
        <ReviewsAdminLink />
      </div>
      <ul class="reviews-list">
        <li v-for="review in reviews" :key="review.id">
          <div class="review-top">
            <ReviewsStars :rating="review.rating" />
            <span class="review-source">{{ review.source_name }}</span>
            <span class="review-date">{{ review.date }}</span>
            <ReviewsAdminLink :review-id="review.id" />
          </div>
          <p v-for="part in reviewParts(review)" :key="part.label" class="review-text">
            <strong v-if="part.label">{{ part.label }}: </strong>{{ part.text }}
          </p>
          <ReviewsPhotos v-if="review.photos.length" :photos="review.photos" :name="name" class="review-gallery" />
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.product-about {
  margin-top: clamp(28px, 4vw, 44px);
  padding-top: clamp(20px, 3vw, 28px);
  border-top: 1px solid rgb(var(--v-border-color));
}

.product-about h2 {
  margin-bottom: 10px;
  font-size: 1.25rem;
  font-weight: 800;
}

.about-tabs {
  margin-bottom: 16px;
  border-bottom: 1px solid rgb(var(--v-border-color));
}

.about-tabs :deep(.v-tab) {
  font-size: 1rem;
  font-weight: 700;
  letter-spacing: normal;
  text-transform: none;
}

.product-description {
  line-height: 1.65;
  white-space: pre-wrap;
}

.reviews-note,
.review-date {
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
}

.reviews-note {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  margin-bottom: 12px;
}

.reviews-list {
  display: grid;
  gap: 12px;
  padding: 0;
  list-style: none;
}

.reviews-list li {
  padding: 16px 18px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
}

.review-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
  margin-bottom: 8px;
}

.review-source {
  padding: 3px 10px;
  border-radius: 20px;
  background: rgb(var(--v-theme-chip));
  font-size: 0.8125rem;
  font-weight: 600;
}

.review-text {
  font-size: 0.9375rem;
  line-height: 1.55;
  white-space: pre-wrap;
}

.review-gallery {
  margin-top: 12px;
}

.review-text + .review-text {
  margin-top: 6px;
}
</style>
