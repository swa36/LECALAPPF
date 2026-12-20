import { createHitTracker, isSecretUrl, removeHydrationPayload, type GoalParams } from '~/utils/metrika'

// Яндекс Метрика. Без номера счётчика (NUXT_PUBLIC_YANDEX_METRIKA_ID) на странице нет никакого кода счётчика.
// Ссылки с секретами (/pay/<токен>/, сброс пароля) в Метрику не попадают: на таком адресе счётчик не подключается,
// переход на /pay/ при работающем счётчике — полная загрузка страницы, а адрес хита дополнительно очищается.
export default defineNuxtPlugin((nuxtApp) => {
  // destr превращает номер из env в число: ym() принимает и то и другое, приводим к строке для единообразия.
  const ymId = String(useRuntimeConfig().public.yandexMetrikaId || '')
  if (!ymId) return

  const win = window as any
  const router = useRouter()
  const tagUrl = 'https://mc.yandex.ru/metrika/tag.js'

  function initTag() {
    // До запуска Вебвизора: в данных гидратации может остаться токен из адреса или заказа.
    removeHydrationPayload(document)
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
    // defer: true — init сам просмотр не считает, первый хит отправляет трекер.
    win.ym(ymId, 'init', {
      clickmap: true,
      trackLinks: true,
      accurateTrackBounce: true,
      webvisor: true,
      defer: true,
      ecommerce: 'dataLayer'
    })
  }

  const tracker = createHitTracker({
    init: initTag,
    hit: (url, options) => win.ym(ymId, 'hit', url, options),
    goal: (name, params) => win.ym(ymId, 'reachGoal', name, params),
  })
  const track = () => tracker.track(window.location.href, document.title)
  // page:finish вызывается после того, как Nuxt обновил заголовок; setTimeout — запас на отрисовку head.
  const trackSoon = () => {
    setTimeout(track, 0)
  }

  // Работающий счётчик (Вебвизор) не должен увидеть адрес с секретом: такой переход — полная загрузка.
  router.beforeEach((to) => {
    if (!tracker.initialised || !isSecretUrl(to.fullPath)) return
    // «Назад» в браузере уже сменил адрес — перезагружаем его, иначе загружаем новый.
    if (window.location.pathname + window.location.search === to.fullPath) window.location.reload()
    else window.location.assign(to.fullPath)
    // Навигация роутера не завершается: страница всё равно уходит на загрузку.
    return new Promise<false>(() => {})
  })

  // Цели — через reachMetrikaGoal (utils/ecommerce.ts): без счётчика вызов ничего не делает.
  nuxtApp.provide('metrikaGoal', (name: string, params: GoalParams) => tracker.reachGoal(name, params))

  nuxtApp.hook('app:mounted', track)
  nuxtApp.hook('page:finish', trackSoon)
  // Смена только запроса (страница каталога, очистка token) не пересоздаёт страницу, и page:finish не будет.
  router.afterEach((to, from, failure) => {
    if (!failure && to.path === from.path && to.fullPath !== from.fullPath) trackSoon()
  })
})
