// Яндекс Метрика. Без номера счётчика (NUXT_PUBLIC_YANDEX_METRIKA_ID) на странице нет никакого кода счётчика.
export default defineNuxtPlugin((nuxtApp) => {
  const ymId = useRuntimeConfig().public.yandexMetrikaId as string
  if (!ymId) return

  const win = window as any
  const router = useRouter()
  let lastHitUrl = ''

  function sendHit() {
    const url = window.location.href
    if (!url || url === lastHitUrl || !win.ym) return
    lastHitUrl = url
    win.ym(ymId, 'hit', url)
  }

  const tagUrl = 'https://mc.yandex.ru/metrika/tag.js'
  win.dataLayer = win.dataLayer || []
  win.ym = win.ym || function () {
    // tag.js ждёт именно объект arguments, как в оригинальном сниппете Метрики.
    (win.ym.a = win.ym.a || []).push(arguments)
  }
  win.ym.l = Date.now()
  if (!Array.from(document.scripts).some(script => script.src === tagUrl)) {
    const tag = document.createElement('script')
    tag.async = true
    tag.src = tagUrl
    document.head.appendChild(tag)
  }

  win.ym(ymId, 'init', {
    clickmap: true,
    trackLinks: true,
    accurateTrackBounce: true,
    webvisor: true,
    defer: true,
    ecommerce: 'dataLayer'
  })

  nuxtApp.hook('app:mounted', sendHit)
  router.afterEach(() => {
    requestAnimationFrame(sendHit)
  })
})
