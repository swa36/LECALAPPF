<script setup lang="ts">
import { SITE } from '~/utils/site'

const messengers = SITE.socials.filter(social => social.key === 'tg' || social.key === 'wa')
</script>

<template>
  <aside class="order-help" aria-label="Помощь с заказом">
    <p>
      <strong>Есть вопрос по заказу?</strong>
      Поможем проверить, подойдёт ли комплект к вашей машине. {{ SITE.hours }}.
    </p>
    <div class="order-help-links">
      <a :href="SITE.phoneHref"><v-icon icon="mdi-phone-outline" size="18" aria-hidden="true" />{{ SITE.phone }}</a>
      <a v-for="item in messengers" :key="item.key" :href="item.href" target="_blank" rel="noopener noreferrer">
        <v-icon :icon="item.icon" size="18" aria-hidden="true" />{{ item.label }}
      </a>
    </div>
  </aside>
</template>

<style scoped>
.order-help {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 20px;
  margin-top: 16px;
  padding: 10px 16px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
  font-size: 0.875rem;
  line-height: 1.45;
}

.order-help p {
  flex: 1 1 260px;
}

.order-help-links {
  display: flex;
  flex-wrap: wrap;
  gap: 0 18px;
}

.order-help-links a {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  color: rgb(var(--v-theme-primary-darken));
  font-weight: 700;
  text-decoration: none;
  white-space: nowrap;
}

.order-help-links a:hover,
.order-help-links a:focus-visible {
  text-decoration: underline;
}
</style>
