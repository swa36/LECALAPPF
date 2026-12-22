<script lang="ts">
import { MAP_TIMEOUT_MS, withTimeout } from '~/utils/yandexMaps'

/* Минимальные типы API Яндекс Карт 2.1, которые нужны оформлению заказа. */
type YEvent = { get: (name: string) => unknown }
type YEvents = { add: (name: string, callback: (event: YEvent) => void) => void }
type YMap = {
  geoObjects: { add: (object: unknown) => void, remove: (object: unknown) => void }
  container: { fitToViewport: () => void }
  events: YEvents
  setBounds: (bounds: number[][], options?: object) => Promise<void>
  setCenter: (center: number[], zoom?: number, options?: object) => Promise<void>
  getZoom: () => number
  destroy: () => void
}
type YObjectManager = {
  add: (data: object) => void
  removeAll: () => void
  getBounds: () => number[][] | null
  objects: {
    events: YEvents
    options: { set: (name: string, value: unknown) => void }
    setObjectOptions: (id: string, options: object) => void
    getById: (id: string) => unknown
  }
  clusters: { options: { set: (name: string, value: unknown) => void } }
}
type YPlacemark = {
  events: YEvents
  geometry: { setCoordinates: (coordinates: number[]) => void, getCoordinates: () => number[] }
}
type YMaps = {
  ready: (callback: () => void, onError?: (error: unknown) => void) => void
  Map: new (element: HTMLElement, state: object, options?: object) => YMap
  ObjectManager: new (options: object) => YObjectManager
  Placemark: new (coordinates: number[], properties: object, options?: object) => YPlacemark
}

// Скрипт Яндекс Карт грузится один раз на страницу, сколько бы раз ни перерисовывали карту.
// После неудачи всё сбрасываем, чтобы «Повторить» загрузил скрипт заново.
let loading: Promise<YMaps> | undefined

function loadYandexMaps(apiKey: string): Promise<YMaps> {
  const win = window as unknown as { ymaps?: YMaps }
  if (loading) return loading
  const script = document.createElement('script')
  const request = withTimeout(new Promise<YMaps>((resolve, reject) => {
    script.src = `https://api-maps.yandex.ru/2.1/?apikey=${encodeURIComponent(apiKey)}&lang=ru_RU`
    script.async = true
    script.onload = () => win.ymaps ? win.ymaps.ready(() => resolve(win.ymaps!), reject) : reject(new Error('ymaps'))
    script.onerror = () => reject(new Error('ymaps'))
    document.head.append(script)
  }), MAP_TIMEOUT_MS).catch((error) => {
    loading = undefined
    script.remove()
    delete win.ymaps
    throw error
  })
  loading = request
  return request
}

/** Метка магазина «LP»: капля фирменного цвета с белой обводкой. */
function lpPin(color: string) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="36" height="46" viewBox="0 0 36 46">`
    + `<path d="M18 44C18 44 3 28 3 18a15 15 0 1 1 30 0c0 10-15 26-15 26z" fill="${color}" stroke="#fff" stroke-width="2.5"/>`
    + `<text x="18" y="22.5" text-anchor="middle" font-family="Montserrat, Arial, sans-serif" font-size="12.5" font-weight="800" fill="#fff">LP</text>`
    + `</svg>`
  return {
    iconLayout: 'default#image',
    iconImageHref: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`,
    iconImageSize: [36, 46],
    iconImageOffset: [-18, -45],
  }
}

const PIN = lpPin('#365edc')
const PIN_SELECTED = lpPin('#b13724')

// Подсказки Яндекс Карт понимают HTML, а адреса приходят от служб доставки.
function escapeHtml(text: string) {
  return text.replace(/[&<>"']/g, char => `&#${char.charCodeAt(0)};`)
}
</script>

<script setup lang="ts">
import type { LatLon, MapPoint } from '~/utils/points'
import { mapBlockedHint } from '~/utils/yandexMaps'

const props = defineProps<{
  apiKey: string
  /** Центр города: с него карта начинает, пока нет пунктов или адреса. */
  center?: LatLon
  /** Пункты выдачи; без них карта показывает адрес доставки. */
  points?: MapPoint[]
  selected?: string
  addressPosition?: LatLon
  label: string
}>()
const emit = defineEmits<{ select: [code: string], pick: [coordinates: LatLon] }>()

const container = useTemplateRef<HTMLElement>('container')
const status = ref<'loading' | 'ready' | 'failed'>('loading')
const blockedHint = ref('')
let ymaps: YMaps | undefined
let map: YMap | undefined
let manager: YObjectManager | undefined
let addressMark: YPlacemark | undefined
let highlighted: string | undefined
let clicked: string | undefined
let resize: ResizeObserver | undefined

function highlight(focus: boolean) {
  if (!manager) return
  if (highlighted && manager.objects.getById(highlighted)) manager.objects.setObjectOptions(highlighted, { ...PIN, zIndex: 0 })
  highlighted = undefined
  const point = props.points?.find(item => item.code === props.selected)
  if (!point) return
  manager.objects.setObjectOptions(point.code, { ...PIN_SELECTED, zIndex: 1000 })
  highlighted = point.code
  // Пункт из списка показываем крупно; по метке на карте покупатель уже попал — карту не двигаем.
  if (focus && map && point.code !== clicked) void map.setCenter([point.lat, point.lon], Math.max(map.getZoom(), 15), { duration: 300 })
  clicked = undefined
}

function showPoints() {
  if (!map || !manager || !props.points) return
  manager.removeAll()
  highlighted = undefined
  manager.add({
    type: 'FeatureCollection',
    features: props.points.map(point => ({
      type: 'Feature',
      id: point.code,
      geometry: { type: 'Point', coordinates: [point.lat, point.lon] },
      properties: { hintContent: [point.address, point.work_time].filter(Boolean).map(escapeHtml).join('<br>') },
    })),
  })
  highlight(false)
  const bounds = manager.getBounds()
  if (props.points.length === 1) void map.setCenter([props.points[0]!.lat, props.points[0]!.lon], 15)
  else if (bounds) void map.setBounds(bounds, { checkZoomRange: true, zoomMargin: 32 })
  else if (props.center) void map.setCenter(props.center, 11)
}

function showAddress(position: LatLon | undefined, focus: boolean) {
  if (!map || !ymaps || props.points) return
  if (!position) {
    if (addressMark) map.geoObjects.remove(addressMark)
    addressMark = undefined
    return
  }
  if (addressMark) {
    const [lat, lon] = addressMark.geometry.getCoordinates()
    // Метку уже поставили кликом или перетаскиванием: карту не двигаем.
    if (Math.abs(lat! - position[0]) < 1e-6 && Math.abs(lon! - position[1]) < 1e-6) return
    addressMark.geometry.setCoordinates(position)
  } else {
    const mark = new ymaps.Placemark(position, { hintContent: 'Перетащите метку к нужному дому' }, {
      ...PIN_SELECTED, draggable: true,
    })
    mark.events.add('dragend', () => {
      const [lat, lon] = mark.geometry.getCoordinates()
      emit('pick', [lat!, lon!])
    })
    map.geoObjects.add(mark)
    addressMark = mark
  }
  if (focus) void map.setCenter(position, Math.max(map.getZoom(), 16), { duration: 300 })
}

async function showMap() {
  status.value = 'loading'
  try {
    ymaps = await loadYandexMaps(props.apiKey)
    if (!container.value) return
    map = new ymaps.Map(container.value, {
      center: props.center ?? [55.75, 37.62],
      zoom: props.center ? 11 : 4,
      controls: ['zoomControl', 'geolocationControl', 'fullscreenControl'],
    }, { suppressMapOpenBlock: true, yandexMapDisablePoiInteractivity: true })
    // Колесо мыши над картой масштабирует её (просьба владельца, 2026-12-21); вне карты прокручивает страницу.
    status.value = 'ready'
    resize = new ResizeObserver(() => map?.container.fitToViewport())
    resize.observe(container.value)

    if (props.points) {
      manager = new ymaps.ObjectManager({ clusterize: true, gridSize: 64, clusterDisableClickZoom: false })
      for (const [name, value] of Object.entries(PIN)) manager.objects.options.set(name, value)
      manager.clusters.options.set('preset', 'islands#blueClusterIcons')
      manager.clusters.options.set('clusterIconColor', '#365edc')
      manager.objects.events.add('click', (event) => {
        clicked = String(event.get('objectId'))
        emit('select', clicked)
      })
      map.geoObjects.add(manager)
      showPoints()
      return
    }
    showAddress(props.addressPosition, true)
    map.events.add('click', (event) => {
      const [lat, lon] = event.get('coords') as LatLon
      showAddress([lat, lon], false)
      emit('pick', [lat, lon])
    })
  } catch {
    resize?.disconnect()
    map?.destroy()
    map = undefined
    blockedHint.value = mapBlockedHint(navigator.userAgent)
    status.value = 'failed'
  }
}

onMounted(showMap)

watch(() => props.points, showPoints)
watch(() => props.selected, () => highlight(true))
watch(() => props.addressPosition, position => showAddress(position, true))
onBeforeUnmount(() => {
  resize?.disconnect()
  map?.destroy()
  map = undefined
})
</script>

<template>
  <div class="delivery-map-wrap">
    <div ref="container" class="delivery-map" role="region" :aria-label="label" />
    <div v-if="status === 'loading'" class="delivery-map-overlay" aria-hidden="true">
      <v-progress-circular indeterminate color="primary" />
    </div>
    <div v-else-if="status === 'failed'" class="delivery-map-overlay delivery-map-failed" role="status">
      <p><strong>Карта не загрузилась.</strong> {{ points ? 'Выберите пункт в списке.' : 'Укажите адрес в поле.' }}</p>
      <p class="text-muted">{{ blockedHint }}</p>
      <v-btn type="button" variant="outlined" size="small" @click="showMap">Повторить</v-btn>
    </div>
  </div>
</template>

<style scoped>
.delivery-map-wrap {
  position: relative;
  isolation: isolate;
}

.delivery-map {
  height: var(--delivery-map-height, clamp(300px, 50vh, 460px));
  overflow: hidden;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
  background: rgba(var(--v-theme-on-surface), 0.04);
}

.delivery-map-overlay {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  padding: 24px;
  text-align: center;
  pointer-events: none;
}

.delivery-map-failed {
  align-content: center;
  gap: 10px;
  font-size: 0.875rem;
}

.delivery-map-failed .v-btn {
  pointer-events: auto;
}
</style>
