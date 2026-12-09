import vuetify from 'vite-plugin-vuetify'

const djangoUrl = 'http://127.0.0.1:8000'

export default defineNuxtConfig({
  app: {
    head: {
      htmlAttrs: { lang: 'ru' },
      titleTemplate: '%s | LEKALA PPF',
      link: [
        { rel: 'icon', href: '/favicon.ico' },
        { rel: 'preconnect', href: 'https://fonts.googleapis.com' },
        { rel: 'preconnect', href: 'https://fonts.gstatic.com', crossorigin: 'anonymous' },
        {
          rel: 'stylesheet',
          href: 'https://fonts.googleapis.com/css2?family=Montserrat:wght@400..800&display=swap',
        },
      ],
    },
  },
  css: ['vuetify/styles', '@mdi/font/css/materialdesignicons.css', '~/assets/storefront.css'],
  build: {
    transpile: ['vuetify'],
  },
  vite: {
    plugins: [vuetify({ autoImport: true })],
  },
  runtimeConfig: {
    apiInternalUrl: djangoUrl,
    public: { siteUrl: '' },
  },
  nitro: {
    devProxy: {
      '/api': { target: `${djangoUrl}/api`, changeOrigin: true },
      '/media': { target: `${djangoUrl}/media`, changeOrigin: true },
    },
  },
  experimental: {
    // Safari до iOS 16.4 не поддерживает import map, которую Nuxt использует для #entry.
    entryImportMap: false,
  },
})
