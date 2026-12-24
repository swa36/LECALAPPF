<script setup lang="ts">
import { shouldLoadPageNavigation } from '~/utils/apiPage'

// Данные шапки и подвала загружаются параллельно с основной страницей.
const loadNavigation = shouldLoadPageNavigation(useError().value?.statusCode)

const { public: { yandexVerification, yandexMetrikaId } } = useRuntimeConfig()

useHead({
  link: yandexMetrikaId ? [{ rel: 'preconnect', href: 'https://mc.yandex.ru' }] : [],
  meta: yandexVerification ? [{ name: 'yandex-verification', content: yandexVerification }] : [],
  // Только в HTML с сервера: после возврата из редактора высоту ставит сама шапка, а скрипт запретил бы CSP.
  script: import.meta.server ? [{
    // Учитываем высоту фиксированной шапки сразу после разбора HTML.
    key: 'header-offset-init',
    tagPosition: 'bodyClose',
    innerHTML: '(function(){var h=document.querySelector(".storefront-header");' +
      'if(h)document.documentElement.style.setProperty("--app-header-height",h.offsetHeight+"px")})()',
  }] : [],
})
</script>

<template>
  <v-app class="storefront">
    <AppHeader :load-navigation="loadNavigation" />
    <v-main class="storefront-main">
      <div class="storefront-container storefront-content">
        <slot />
      </div>
    </v-main>
    <AppFooter :load-navigation="loadNavigation" />
    <PdnAgreementBar />
  </v-app>
</template>

<style>
/* Полоса согласия (PdnAgreementBar) не закрывает низ подвала. */
.v-application.storefront {
  padding-bottom: var(--pdn-bar-height, 0px);
}

.storefront-container {
  max-width: 1200px;
  margin-inline: auto;
  padding-inline: 20px;
}

.storefront-content {
  padding-block: 24px;
}

.v-main.storefront-main {
  padding-top: var(--app-header-height, 114px);
  transition: none;
}

.storefront-prose {
  line-height: 1.65;
  overflow-wrap: anywhere;
}

.storefront-prose :where(p, h2, h3, h4, ul, ol, table, blockquote) {
  margin-block: 0 0.9em;
}

.storefront-prose :where(ul, ol) {
  padding-inline-start: 1.5em;
}

.storefront-prose :where(img, video) {
  max-width: 100%;
  height: auto;
}

.storefront-prose a {
  color: rgb(var(--v-theme-primary-darken));
}

@media (max-width: 767px) {
  .storefront-container {
    padding-inline: 12px;
  }

  .v-main.storefront-main {
    padding-top: var(--app-header-height, 166px);
  }
}
</style>
