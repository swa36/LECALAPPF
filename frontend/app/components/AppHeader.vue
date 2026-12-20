<script setup lang="ts">
import { useAuth } from '~/composables/useAuth'
import { usePagesMenu } from '~/composables/usePagesMenu'
import { SITE } from '~/utils/site'

const props = defineProps<{ loadNavigation: boolean }>()
const pagesRequest = props.loadNavigation ? usePagesMenu() : undefined
const pages = computed(() => pagesRequest?.data.value ?? [])
const { me, loadSession } = useAuth()
const { cart, load: loadCart, loadSession: loadCartSession } = useCart()
const count = computed(() => cart.value?.count ?? 0)

const headerRef = useTemplateRef<HTMLElement>('headerRef')
const catalogButton = useTemplateRef<HTMLButtonElement>('catalogButton')
const headerHidden = ref(false)
const catalogOpen = ref(false)
const route = useRoute()

let lastScrollY = 0
let headerResizeObserver: ResizeObserver | undefined
const SHOW_TOP_OFFSET = 80
const HIDE_SCROLL_DELTA = 8

function onScroll() {
  const currentY = Math.max(0, window.scrollY)
  if (currentY < SHOW_TOP_OFFSET || currentY < lastScrollY) {
    headerHidden.value = false
    lastScrollY = currentY
  } else if (currentY - lastScrollY > HIDE_SCROLL_DELTA) {
    headerHidden.value = true
    lastScrollY = currentY
  }
}

function updateHeaderOffset() {
  if (!headerRef.value) return
  document.documentElement.style.setProperty('--app-header-height', `${headerRef.value.offsetHeight}px`)
}

watch(catalogOpen, (open) => {
  if (open) return
  headerHidden.value = false
  catalogButton.value?.focus({ preventScroll: true })
}, { flush: 'post' })

watch(() => route.fullPath, () => {
  catalogOpen.value = false
  headerHidden.value = false
})

if (import.meta.client) {
  watch(() => me.value?.email, () => {
    cart.value = null
    void loadCart().catch(() => undefined)
  })
}

onMounted(() => {
  updateHeaderOffset()
  if (headerRef.value && 'ResizeObserver' in window) {
    headerResizeObserver = new ResizeObserver(updateHeaderOffset)
    headerResizeObserver.observe(headerRef.value)
  }
  lastScrollY = window.scrollY
  window.addEventListener('resize', updateHeaderOffset, { passive: true })
  window.addEventListener('scroll', onScroll, { passive: true })
})

onUnmounted(() => {
  headerResizeObserver?.disconnect()
  window.removeEventListener('resize', updateHeaderOffset)
  window.removeEventListener('scroll', onScroll)
  document.documentElement.style.removeProperty('--app-header-height')
})

await Promise.all([
  pagesRequest,
  // При сбое API шапка всё равно показывает ссылку на вход.
  props.loadNavigation ? loadSession().catch(() => undefined) : undefined,
  props.loadNavigation ? loadCartSession() : undefined,
])
</script>

<template>
  <header
    ref="headerRef"
    class="storefront-header"
    :class="{ 'header-hidden': headerHidden && !catalogOpen }"
  >
    <div class="top-row">
      <div class="storefront-container top-container">
        <nav class="top-menu" aria-label="Информация о магазине">
          <NuxtLink v-for="page in pages" :key="page.path" :to="page.path" class="top-link">
            {{ page.title }}
          </NuxtLink>
        </nav>
        <ThemeSwitch />
        <div class="phone-section">
          <a :href="SITE.phoneHref" :aria-label="`Позвонить: ${SITE.phone}`">
            <v-icon class="phone-icon" icon="mdi-phone" size="20" aria-hidden="true" />
            <span class="phone-number">{{ SITE.phone }}</span>
          </a>
        </div>
      </div>
    </div>

    <div class="main-row">
      <div class="storefront-container main-container">
        <div class="brand-block">
          <NuxtLink to="/" class="logo-image-wrapper v-theme--light">
            <LogoLekala :height="30" />
          </NuxtLink>
          <button
            ref="catalogButton"
            type="button"
            class="catalog-button"
            aria-haspopup="dialog"
            aria-controls="storefront-catalog"
            :aria-expanded="catalogOpen"
            @click="catalogOpen = !catalogOpen"
          >
            <v-icon icon="mdi-menu" size="20" aria-hidden="true" />
            Каталог
          </button>
        </div>

        <SearchBox class="search-wrapper" />
        <div class="header-links">
          <HeaderIconLink class="car-link" to="/cars/" icon="mdi-car-side" label="Подбор по авто" />
          <HeaderIconLink
            :to="me ? '/account/' : '/login/'"
            :icon="me ? 'mdi-account-circle-outline' : 'mdi-login'"
            :label="me ? 'Кабинет' : 'Войти'"
          />
          <div class="cart-link">
            <HeaderIconLink
              to="/cart/"
              icon="mdi-cart-outline"
              label="Корзина"
              :aria-label="count ? `Корзина, товаров: ${count}` : 'Корзина'"
            />
            <span v-if="count" class="cart-count" aria-hidden="true">{{ count }}</span>
          </div>
        </div>
      </div>
    </div>
  </header>

  <CatalogMenu v-model="catalogOpen" :pages="pages" />
</template>

<style scoped>
.storefront-header {
  position: fixed;
  inset: 0 0 auto;
  z-index: 1000;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  transform: translateY(0);
  transition: transform 0.3s ease;
}

.storefront-header.header-hidden:not(:focus-within) {
  transform: translateY(-100%);
}

.top-row {
  border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
}

.top-container {
  display: flex;
  align-items: center;
  gap: 16px;
  min-height: 37px;
  font-size: 13px;
}

.top-menu {
  flex: 1;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 20px;
  align-items: center;
  padding-block: 4px;
}

.top-link {
  color: rgb(var(--v-theme-muted));
  text-decoration: none;
}

.phone-section {
  white-space: nowrap;
  font-weight: 700;
}

.phone-section a {
  color: inherit;
  text-decoration: none;
}

.phone-section .phone-icon {
  display: none;
}

.top-link:hover,
.phone-section a:hover {
  color: rgb(var(--v-theme-primary-darken));
}

.main-row {
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.08);
}

.main-container {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 16px;
  min-height: 76px;
  padding-block: 8px;
}

.brand-block {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px 6px 6px;
  border-radius: 12px;
  background: rgb(var(--v-theme-primary));
  color: rgb(var(--v-theme-on-primary));
}

.logo-image-wrapper {
  display: flex;
  align-items: center;
  padding: 5px 8px;
  border-radius: 8px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
}

.catalog-button {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 40px;
  padding-inline: 5px;
  border-radius: 6px;
  font-size: 15px;
  font-weight: 700;
}

.catalog-button:hover {
  background: rgba(var(--v-theme-on-primary), 0.12);
}

.header-links {
  display: flex;
  align-items: stretch;
  gap: 4px;
}

.cart-link {
  position: relative;
  display: flex;
}

.cart-count {
  position: absolute;
  top: 0;
  left: calc(50% + 5px);
  min-width: 16px;
  padding-inline: 3px;
  border-radius: 999px;
  background: rgb(var(--v-theme-primary));
  color: rgb(var(--v-theme-on-primary));
  font-size: 0.625rem;
  font-weight: 750;
  line-height: 16px;
  text-align: center;
  pointer-events: none;
}

@media (max-width: 767px) {
  .top-container {
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 4px 6px;
    padding-block: 3px;
    font-size: 12px;
  }

  .top-menu {
    display: none;
  }

  .main-container {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px 6px;
  }

  .brand-block {
    justify-self: start;
    gap: 4px;
    padding-right: 6px;
  }

  .logo-image-wrapper {
    padding-inline: 5px;
  }

  .logo-image-wrapper :deep(.logo-lekala) {
    width: clamp(76px, 26vw, 125px);
    height: auto;
  }

  .catalog-button {
    gap: 2px;
    font-size: 13px;
  }

  .search-wrapper {
    grid-area: 2 / 1 / 3 / -1;
  }

  .header-links {
    grid-area: 1 / 2;
  }
}

@media (max-width: 520px) {
  .car-link {
    min-width: 36px;
  }

  .car-link :deep(.label) {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
}

@media (max-width: 460px) {
  .header-links :deep(.header-icon-link) {
    min-width: 36px;
    min-height: 40px;
  }

  .header-links :deep(.label) {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
}

@media (max-width: 380px) {
  .logo-image-wrapper :deep(.logo-lekala) {
    width: 76px;
  }

  .catalog-button .v-icon {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .storefront-header {
    transition: none;
  }
}

@media (width < 600px) {
  .top-container {
    flex-wrap: nowrap;
  }

  .phone-section a {
    display: grid;
    min-width: 34px;
    min-height: 34px;
    place-items: center;
  }

  .phone-section .phone-icon {
    display: inline-flex;
  }

  .phone-number {
    display: none;
  }
}
</style>
