<script setup lang="ts">
import { useCategoriesRoots } from '~/composables/useCategoriesRoots'
import { usePagesMenu } from '~/composables/usePagesMenu'
import { SITE } from '~/utils/site'
import { staticPagePath } from '~/utils/staticPages'

const props = defineProps<{ loadNavigation: boolean }>()
const pagesRequest = props.loadNavigation ? usePagesMenu() : undefined
const categoriesRequest = props.loadNavigation ? useCategoriesRoots() : undefined
const pages = computed(() => pagesRequest?.data.value ?? [])
const categories = computed(() => categoriesRequest?.data.value ?? [])

const year = new Date().getFullYear()

await Promise.all([
  pagesRequest,
  categoriesRequest && !categoriesRequest.data.value && !categoriesRequest.error.value
    ? categoriesRequest.execute()
    : undefined,
])
</script>

<template>
  <footer class="site-footer">
    <div class="storefront-container footer-wrap">
      <div class="footer-grid">
        <div class="footer-brand">
          <NuxtLink to="/" class="footer-logo-link v-theme--light">
            <LogoLekala :height="30" />
          </NuxtLink>
          <p>Интернет-магазин готовых лекал PPF для авто и мото</p>

          <div class="footer-socials">
            <a
              v-for="social in SITE.socials"
              :key="social.key"
              :href="social.href"
              :aria-label="social.label"
              class="footer-social"
              target="_blank"
              rel="noopener noreferrer"
            >
              <v-icon :icon="social.icon" size="18" aria-hidden="true" />
            </a>
          </div>
        </div>

        <div>
          <h2 class="footer-col-title">Каталог</h2>
          <nav class="footer-nav" aria-label="Каталог в подвале">
            <NuxtLink v-for="category in categories" :key="category.path" :to="category.path">
              {{ category.name }}
            </NuxtLink>
            <NuxtLink to="/cars/">Подбор по авто</NuxtLink>
          </nav>
        </div>

        <div v-if="pages.length">
          <h2 class="footer-col-title">Покупателям</h2>
          <nav class="footer-nav" aria-label="Покупателям">
            <NuxtLink v-for="page in pages" :key="page.path" :to="page.path">
              {{ page.title }}
            </NuxtLink>
          </nav>
        </div>

        <div>
          <h2 class="footer-col-title">Контакты</h2>
          <ul class="footer-contacts">
            <li><a :href="SITE.phoneHref">{{ SITE.phone }}</a></li>
            <li><a :href="`mailto:${SITE.email}`">{{ SITE.email }}</a></li>
            <li>{{ SITE.address }}</li>
            <li>{{ SITE.hours }}</li>
          </ul>
        </div>
      </div>

      <div class="footer-bottom">
        <p class="footer-copy">© {{ year }} LekalaPPF</p>
        <nav class="footer-legal" aria-label="Правовые документы">
          <NuxtLink :to="staticPagePath('rules')">Договор-оферта</NuxtLink>
          <NuxtLink :to="staticPagePath('policy')">Политика конфиденциальности</NuxtLink>
        </nav>
      </div>
    </div>
  </footer>
</template>

<style scoped>
.site-footer {
  margin-top: 26px;
  background: rgb(var(--v-theme-footer));
  color: rgba(var(--v-theme-on-footer), 0.8);
  font-size: 13px;
  line-height: 1.6;
}

.footer-wrap {
  padding-block: 36px 20px;
}

.footer-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) repeat(2, minmax(0, 1fr)) minmax(0, 1.3fr);
  gap: 24px;
  margin-bottom: 24px;
}

.footer-logo-link {
  display: inline-flex;
  padding: 6px 8px;
  margin-bottom: 10px;
  border-radius: 8px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
}

.footer-col-title {
  margin-bottom: 12px;
  color: rgb(var(--v-theme-on-footer));
  font-size: 14px;
  font-weight: 700;
}

.footer-nav,
.footer-contacts {
  display: flex;
  flex-direction: column;
  gap: 7px;
  overflow-wrap: anywhere;
}

.footer-contacts {
  padding: 0;
  list-style: none;
}

.footer-nav a,
.footer-contacts a,
.footer-legal a {
  align-self: flex-start;
  color: inherit;
  text-decoration: none;
}

.footer-nav a:hover,
.footer-contacts a:hover,
.footer-legal a:hover {
  color: rgb(var(--v-theme-on-footer));
  text-decoration: underline;
}

.footer-socials {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.footer-social {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  background: rgba(var(--v-theme-on-footer), 0.08);
  color: inherit;
  text-decoration: none;
}

.footer-social:hover {
  background: rgba(var(--v-theme-on-footer), 0.16);
  color: rgb(var(--v-theme-on-footer));
}

.footer-bottom {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 24px;
  padding-top: 14px;
  border-top: 1px solid rgba(var(--v-theme-on-footer), 0.14);
  font-size: 12px;
}

.footer-legal {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
}

.footer-copy {
  color: rgba(var(--v-theme-on-footer), 0.65);
}

@media (max-width: 900px) {
  .footer-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 22px 16px;
  }

  .footer-wrap {
    padding-block: 28px 20px;
  }
}
</style>
