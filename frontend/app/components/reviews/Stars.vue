<script setup lang="ts">
defineProps<{ rating: number }>()
</script>

<template>
  <span class="review-stars" role="img" :aria-label="`Оценка ${rating} из 5`">
    <v-icon v-for="star in 5" :key="star" :icon="star <= rating ? 'mdi-star' : 'mdi-star-outline'" size="18" aria-hidden="true" />
  </span>
</template>

<style scoped>
.review-stars {
  display: inline-flex;
  color: #eda214;
}
</style>
