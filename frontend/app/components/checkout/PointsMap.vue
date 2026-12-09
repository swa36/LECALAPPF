<script lang="ts">
// Скрипт карт один на страницу, сколько бы раз ни открывали выбор пункта.
const scripts = new Map<string, Promise<unknown>>()
</script>

<script setup lang="ts">
import type { components } from '~/types/api'
import { mappablePoints } from '~/utils/points'

type Point = components['schemas']['Point']

const props = defineProps<{ points: Point[], apiKey: string }>()
const selected = defineModel<string | undefined>()

type YMaps = {
  ready: (callback: () => void) => void
  Map: new (element: HTMLElement, state: object, options?: object) => YMap
  Placemark: new (coords: number[], properties: object, options?: object) => YPlacemark
}
type YMap = { geoObjects: { add: (object: unknown) => void, removeAll: () => void, getBounds: () => number[][] | null }, setBounds: (bounds: number[][], options?: object) => void, setCenter: (center: number[], zoom?: number) => void, destroy: () => void }
type YPlacemark = { events: { add: (event: string, callback: () => void) => void } }

const container = ref<HTMLElement>()
const failed = ref(false)
let map: YMap | undefined

function loadYandexMaps(apiKey: string): Promise<YMaps> {
  const win = window as unknown as { ymaps?: YMaps }
  if (win.ymaps) return new Promise(resolve => win.ymaps!.ready(() => resolve(win.ymaps!)))
  let loading = scripts.get(apiKey) as Promise<YMaps> | undefined
  if (!loading) {
    loading = new Promise<YMaps>((resolve, reject) => {
      const script = document.createElement('script')
      script.src = `https://api-maps.yandex.ru/2.1/?apikey=${encodeURIComponent(apiKey)}&lang=ru_RU`
      script.async = true
      script.onload = () => win.ymaps ? win.ymaps.ready(() => resolve(win.ymaps!)) : reject(new Error('ymaps'))
      script.onerror = () => {
        scripts.delete(apiKey)
        script.remove()
        reject(new Error('ymaps'))
      }
      document.head.append(script)
    })
    scripts.set(apiKey, loading)
  }
  return loading
}

// Балун Яндекс Карт понимает HTML, а адреса приходят от служб доставки.
function escapeHtml(text: string) {
  return text.replace(/[&<>"']/g, char => `&#${char.charCodeAt(0)};`)
}

async function draw(fit = true) {
  if (!container.value) return
  try {
    const ymaps = await loadYandexMaps(props.apiKey)
    if (!container.value) return
    const points = mappablePoints(props.points)
    map ??= new ymaps.Map(container.value, { center: [55.75, 37.62], zoom: 10, controls: ['zoomControl'] })
    map.geoObjects.removeAll()
    for (const point of points) {
      const placemark = new ymaps.Placemark([point.lat, point.lon], {
        hintContent: escapeHtml(point.address),
        balloonContent: [point.address, point.work_time].filter(Boolean).map(escapeHtml).join('<br>'),
      }, { preset: point.code === selected.value ? 'islands#redDotIcon' : 'islands#blueDotIcon' })
      placemark.events.add('click', () => { selected.value = point.code })
      map.geoObjects.add(placemark)
    }
    if (!fit) return
    const bounds = map.geoObjects.getBounds()
    if (points.length === 1) map.setCenter([points[0]!.lat, points[0]!.lon], 14)
    else if (bounds) map.setBounds(bounds, { checkZoomRange: true, zoomMargin: 24 })
  } catch {
    failed.value = true
  }
}

onMounted(() => draw())
watch(() => props.points, () => draw())
watch(selected, () => draw(false))
onBeforeUnmount(() => {
  map?.destroy()
  map = undefined
})
</script>

<template>
  <div v-if="!failed" ref="container" class="points-map" role="presentation" />
</template>

<style scoped>
.points-map {
  height: 320px;
  margin-bottom: 12px;
  overflow: hidden;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
}
</style>
