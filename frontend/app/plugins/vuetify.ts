import { createVuetify } from 'vuetify'
import { aliases, mdi } from 'vuetify/iconsets/mdi'
import { ru } from 'vuetify/locale'

export default defineNuxtPlugin({
  name: 'vuetify',
  setup(nuxtApp) {
    const vuetify = createVuetify({
      ssr: true,
      defaults: {
        global: {
          style: { fontFamily: "'Montserrat Variable', 'Montserrat', sans-serif" },
        },
      },
      icons: { defaultSet: 'mdi', aliases, sets: { mdi } },
      locale: { locale: 'ru', messages: { ru } },
      theme: {
        defaultTheme: 'light',
        themes: {
          light: {
            dark: false,
            colors: {
              primary: '#365edc',
              'primary-darken': '#2747b3',
              background: '#f4f6fb',
              surface: '#ffffff',
              'on-background': '#1d2433',
              'on-surface': '#1d2433',
              muted: '#6b7385',
              chip: '#eef1f8',
              footer: '#0f1830',
            },
            variables: {
              'border-color': '#e3e7ef',
              'border-opacity': 1,
              'high-emphasis-opacity': 1,
            },
          },
          dark: {
            dark: true,
            colors: {
              primary: '#5b7ff0',
              'primary-darken': '#7d9bff',
              background: '#10141c',
              surface: '#181e29',
              'on-background': '#e7ebf3',
              'on-surface': '#e7ebf3',
              muted: '#98a2b6',
              chip: '#222a38',
              footer: '#0b0f17',
            },
            variables: {
              'border-color': '#2a3242',
              'border-opacity': 1,
            },
          },
        },
      },
    })

    nuxtApp.vueApp.use(vuetify)
    return { provide: { vuetify } }
  },
})
