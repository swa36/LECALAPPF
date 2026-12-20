import vuetify from 'vite-plugin-vuetify'

const djangoUrl = 'http://127.0.0.1:8000'

export default defineNuxtConfig({
  app: {
    head: {
      htmlAttrs: { lang: 'ru' },
      titleTemplate: '%s | LEKALA PPF',
      meta: [
        { property: 'og:site_name', content: 'LEKALA PPF' },
        { property: 'og:locale', content: 'ru_RU' },
        { name: 'twitter:card', content: 'summary_large_image' },
      ],
      link: [
        { rel: 'icon', href: '/favicon.ico' },
      ],
    },
  },
  css: [
    'vuetify/styles',
    '@mdi/font/css/materialdesignicons.css',
    '@fontsource-variable/montserrat',
    '~/assets/storefront.css',
  ],
  build: {
    transpile: ['vuetify'],
  },
  vite: {
    plugins: [vuetify({ autoImport: true })],
  },
  runtimeConfig: {
    apiInternalUrl: djangoUrl,
    // report — CSP только сообщает о нарушениях (server/utils/csp.ts), enforce — блокирует.
    cspMode: 'report',
    // imageProxy: '/thumb' на проде (deploy/docker-compose.yml) — уменьшенные WebP фото.
    public: { siteUrl: '', yandexMetrikaId: '', yandexVerification: '', imageProxy: '' },
  },
  nitro: {
    devProxy: {
      // Django сверяет Origin браузера с Host при проверке CSRF.
      '/api': { target: `${djangoUrl}/api`, changeOrigin: false },
      '/media': { target: `${djangoUrl}/media`, changeOrigin: true },
    },
  },
  experimental: {
    // Safari до iOS 16.4 не поддерживает import map, которую Nuxt использует для #entry.
    entryImportMap: false,
  },
})
