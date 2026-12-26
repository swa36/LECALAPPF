<script setup lang="ts">
/** Ссылка в админку для суперпользователя: на отзыв, а без reviewId — на весь список. */
defineProps<{ reviewId?: number }>()

const { me } = useAuth()
</script>

<template>
  <!-- Право проверяет сервер и сам перенаправляет: адреса админки в странице нет. -->
  <a
    v-if="me?.can_open_reviews_admin"
    :href="reviewId ? `/api/v1/reviews/${reviewId}/admin/` : '/api/v1/reviews/admin/'"
    target="_blank"
    rel="noopener nofollow"
    class="review-admin"
  >
    <v-icon icon="mdi-pencil-outline" size="16" aria-hidden="true" />
    {{ reviewId ? 'В админку' : 'Все отзывы в админке' }}
  </a>
</template>

<style scoped>
.review-admin {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.8125rem;
  font-weight: 600;
  text-decoration: none;
}

.review-admin:hover,
.review-admin:focus-visible {
  text-decoration: underline;
}
</style>
