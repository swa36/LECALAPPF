<script setup lang="ts">
import { useDisplay } from 'vuetify'
import type { components } from '~/types/api'
import { formatCartPrice } from '~/utils/cart'
import { DELIVERY_COUNTRIES, type CheckoutDelivery, type DeliveryCountry } from '~/utils/checkout'
import {
  cheapestTariffs, courierAddress, deliveryDays, mappablePoints, pointsCount,
  type DeliveryMode, type LatLon,
} from '~/utils/points'

type City = components['schemas']['City']
type Point = components['schemas']['Point']
type Address = components['schemas']['Address']
type Carrier = components['schemas']['Carrier']
type Tariff = components['schemas']['Tariff']
type Quote = { status: 'loading' | 'ready' | 'failed', best: Record<string, Tariff> }
type Way = { key: string, mode: DeliveryMode | 'pickup', carrier?: Carrier, title: string, price: string, note: string }

const props = defineProps<{
  errors: Record<string, string>
  carriers: Carrier[]
  mapsKey: string | null
  /** Доставка ТК включена в админке; без неё остаётся только самовывоз. */
  deliveryEnabled: boolean
  pickup: { address: string } | null
}>()
/** Выбранный способ получения; null — ещё не выбран. */
const delivery = defineModel<CheckoutDelivery | null>({ required: true })
/** Примерная стоимость выбранной ТК: undefined — ещё считается или город не выбран, null — уточнит менеджер. */
const estimate = defineModel<Tariff | null | undefined>('estimate')
/** Куда и как везём — для свёрнутого шага. */
const summary = defineModel<string>('summary', { default: '' })

const api = useStorefrontApi()
const base = '/api/v1/delivery/'
const uid = useId()
const { mdAndUp } = useDisplay()

const country = ref<DeliveryCountry>('RU')
const city = ref<City | null>(null)
const cityQuery = ref('')
const cities = ref<City[]>([])
const citiesStatus = ref<'idle' | 'loading' | 'failed'>('idle')

const way = ref<string | null>(null)
const mode = computed<DeliveryMode | 'pickup' | null>(() => way.value === 'pickup' ? 'pickup' : (way.value?.split(':')[0] as DeliveryMode | undefined) ?? null)
const carrierKey = computed(() => mode.value === 'point' || mode.value === 'courier' ? way.value!.split(':')[1] : undefined)
const carrier = computed(() => props.carriers.find(item => item.key === carrierKey.value))

const points = ref<Point[]>([])
const pointsStatus = ref<'idle' | 'loading' | 'failed'>('idle')
const pointCode = ref<string>()
const pointQuery = ref<string | null>('')
const manualPoint = ref(false)
const pointList = useTemplateRef<HTMLElement>('pointList')
/** Выбор пункта на телефоне — отдельный экран: список или карта. */
const sheet = ref<'none' | 'list' | 'map'>('none')
const preview = ref<string>()

const courierStreet = ref('')
const flat = ref('')
const pickupAddress = ref('')
const suggestions = ref<Address[]>([])
const addressMenu = ref(false)
// Адрес, выбранный из подсказок или на карте: по нему новые подсказки не нужны.
let confirmedAddress = ''
const addressStatus = ref<'idle' | 'loading' | 'failed'>('idle')
const addressLocations = ref<Partial<Record<DeliveryMode, { value: string, coordinates: LatLon }>>>({})

const quotes = ref<Partial<Record<DeliveryMode, Quote>>>({})
const quote = computed(() => mode.value === 'point' || mode.value === 'courier' ? quotes.value[mode.value] : undefined)
const tariff = computed(() => carrierKey.value ? quote.value?.best[carrierKey.value] : undefined)

const carrierPoints = computed(() => points.value.filter(point => point.provider === carrierKey.value))
const usesPointList = computed(() => mode.value === 'point' && !manualPoint.value && carrierPoints.value.length > 0)
const visiblePoints = computed(() => {
  const query = pointQuery.value?.trim().toLocaleLowerCase('ru') ?? ''
  return carrierPoints.value.filter(point => point.address.toLocaleLowerCase('ru').includes(query))
})
const mapPoints = computed(() => mappablePoints(visiblePoints.value))
const selectedPoint = computed(() => carrierPoints.value.find(point => point.code === pointCode.value))
const previewPoint = computed(() => carrierPoints.value.find(point => point.code === preview.value))
const address = computed({
  get: () => mode.value === 'point' ? pickupAddress.value : courierStreet.value,
  set: (value: string) => {
    if (mode.value === 'point') pickupAddress.value = value
    else courierStreet.value = value
  },
})
const center = computed<LatLon | undefined>(() => city.value?.lat !== undefined && city.value?.lon !== undefined
  ? [city.value.lat, city.value.lon]
  : undefined)
const addressPosition = computed(() => {
  const location = mode.value === 'point' || mode.value === 'courier' ? addressLocations.value[mode.value] : undefined
  return location?.value === address.value ? location.coordinates : undefined
})
const waitingForPoints = computed(() => mode.value === 'point' && pointsStatus.value === 'loading')
const inlinePoints = computed(() => usesPointList.value && mdAndUp.value)
const showAddressMap = computed(() => !!props.mapsKey && (mode.value === 'courier' || (mode.value === 'point' && !usesPointList.value)))

function priceText(forMode: DeliveryMode, key: string) {
  const forQuote = quotes.value[forMode]
  if (!forQuote || forQuote.status === 'loading') return 'Считаем…'
  const best = forQuote.best[key]
  return best ? `≈ ${formatCartPrice(best.price)}` : 'уточнит менеджер'
}

function noteText(forMode: DeliveryMode, key: string) {
  const best = quotes.value[forMode]?.best[key]
  const parts = [best ? deliveryDays(best) : '']
  if (forMode === 'point' && pointsStatus.value === 'idle') {
    const count = points.value.filter(point => point.provider === key).length
    parts.push(count ? pointsCount(count) : 'адрес пункта укажете сами')
  }
  return parts.filter(Boolean).join(', ')
}

const ways = computed<Way[]>(() => {
  const list: Way[] = []
  if (props.deliveryEnabled && city.value) {
    for (const item of props.carriers) {
      for (const forMode of ['point', 'courier'] as const) {
        if (forMode === 'point' ? !item.point : !item.door) continue
        list.push({
          key: `${forMode}:${item.key}`, mode: forMode, carrier: item,
          title: `${item.name}, ${forMode === 'point' ? 'пункт выдачи' : 'курьер до двери'}`,
          price: priceText(forMode, item.key), note: noteText(forMode, item.key),
        })
      }
    }
  }
  if (props.pickup) list.push({ key: 'pickup', mode: 'pickup', title: 'Самовывоз со склада', price: 'бесплатно', note: props.pickup.address })
  return list
})

// Без доставки ТК самовывоз — единственный способ: выбираем его сразу.
watch(() => [props.deliveryEnabled, props.pickup] as const, ([enabled, pickup]) => {
  if (!enabled && pickup) way.value = 'pickup'
}, { immediate: true })

watchEffect(() => {
  if (mode.value === 'pickup') {
    delivery.value = { method: 'pickup' }
    estimate.value = null
    summary.value = props.pickup ? `Самовывоз: ${props.pickup.address}` : 'Самовывоз'
    return
  }
  if (!mode.value) {
    delivery.value = null
    estimate.value = undefined
    summary.value = ''
    return
  }
  delivery.value = {
    method: mode.value,
    country: country.value,
    city: city.value?.name,
    city_guid: city.value?.city_guid,
    provider: carrierKey.value,
    tariff_id: tariff.value?.id,
    address: mode.value === 'courier' ? courierAddress(courierStreet.value, flat.value) : undefined,
    point_code: usesPointList.value ? pointCode.value : undefined,
    point_address: mode.value === 'point' && !usesPointList.value ? pickupAddress.value : undefined,
  }
  estimate.value = !city.value || quote.value?.status === 'loading' ? undefined : (tariff.value ?? null)
  const place = mode.value === 'courier'
    ? `курьер: ${courierAddress(courierStreet.value, flat.value)}`
    : `пункт выдачи: ${selectedPoint.value?.address ?? pickupAddress.value}`
  const cityName = city.value?.name ?? ''
  summary.value = `${carrier.value?.name ?? ''}, ${place}${cityName && !place.includes(cityName) ? `, ${cityName}` : ''}`
})

function cityTitle(item: City) {
  return item.region ? `${item.name}, ${item.region}` : item.name
}

/** Город в запросах к API доставки: зарубежный ApiShip ищет по стране и названию. */
function location(item: City) {
  return { country: item.country, city_guid: item.city_guid, city: item.name }
}

function debounce(action: () => void) {
  let timer: ReturnType<typeof setTimeout> | undefined
  onBeforeUnmount(() => clearTimeout(timer))
  return () => {
    clearTimeout(timer)
    timer = setTimeout(action, 300)
  }
}

watch(cityQuery, debounce(async () => {
  const q = cityQuery.value?.trim() ?? ''
  const forCountry = country.value
  if (q.length < 2 || (city.value && q === cityTitle(city.value))) return
  citiesStatus.value = 'loading'
  try {
    const found = await api.get<City[]>(`${base}suggest-cities/`, { q, country: forCountry })
    if (q !== cityQuery.value?.trim() || forCountry !== country.value) return
    cities.value = found
    citiesStatus.value = 'idle'
  } catch {
    if (q !== cityQuery.value?.trim() || forCountry !== country.value) return
    cities.value = []
    citiesStatus.value = 'failed'
  }
}))

watch(address, debounce(async () => {
  const q = address.value.trim()
  const forCity = city.value
  const cityGuid = forCity?.city_guid
  const currentMode = mode.value
  suggestions.value = []
  if (q.length < 3 || !forCity || usesPointList.value || q === confirmedAddress) return
  const found = await api.get<Address[]>(`${base}suggest-address/`, { ...location(forCity), q }).catch(() => [])
  if (cityGuid === city.value?.city_guid && q === address.value.trim() && currentMode === mode.value) {
    suggestions.value = found
  }
}))

let pointRequest = 0
async function loadPoints(forCity: City) {
  const request = ++pointRequest
  pointsStatus.value = 'loading'
  try {
    // Все пункты включённых в админке ТК: переключение ТК не ходит в ApiShip ещё раз.
    // Сервер сам ждал ApiShip; при отказе сразу показываем ввод адреса и карту, без повтора.
    const found = await api.request<Point[]>(`${base}points/`, { query: location(forCity), noRetry: true })
    if (request !== pointRequest) return
    points.value = found
    pointsStatus.value = 'idle'
  } catch {
    if (request === pointRequest) pointsStatus.value = 'failed'
  }
}

let quoteRequest = 0
async function loadQuote(forCity: City, forMode: DeliveryMode) {
  if (quotes.value[forMode]) return
  const request = quoteRequest
  quotes.value[forMode] = { status: 'loading', best: {} }
  try {
    await api.get<void>('/api/v1/account/csrf/')
    const found = await api.request<Tariff[]>(`${base}calculate/`, {
      method: 'POST', body: { ...location(forCity), to_point: forMode === 'point' },
    })
    if (request === quoteRequest) quotes.value[forMode] = { status: 'ready', best: cheapestTariffs(found) }
  } catch {
    // Без расчёта заказ всё равно оформляется: стоимость уточнит менеджер.
    if (request === quoteRequest) quotes.value[forMode] = { status: 'failed', best: {} }
  }
}

let addressRequest = 0
function resetAddressStatus() {
  addressRequest++
  addressStatus.value = 'idle'
}

function resetPlace() {
  pointCode.value = undefined
  pointQuery.value = ''
  manualPoint.value = false
  preview.value = undefined
  sheet.value = 'none'
  resetAddressStatus()
}

function chooseCity(value: City | null) {
  pointRequest++
  quoteRequest++
  city.value = value
  citiesStatus.value = 'idle'
  points.value = []
  pointsStatus.value = 'idle'
  quotes.value = {}
  if (way.value !== 'pickup') way.value = null
  courierStreet.value = ''
  flat.value = ''
  pickupAddress.value = ''
  addressLocations.value = {}
  suggestions.value = []
  confirmedAddress = ''
  resetPlace()
  if (!value) return
  void loadPoints(value)
  // Обе цены нужны сразу: в списке способов у каждого своя.
  if (props.carriers.some(item => item.point)) void loadQuote(value, 'point')
  if (props.carriers.some(item => item.door)) void loadQuote(value, 'courier')
}

function chooseCountry(value: DeliveryCountry) {
  if (value === country.value) return
  country.value = value
  cityQuery.value = ''
  cities.value = []
  chooseCity(null)
}

function chooseWay(key: string) {
  if (key === way.value) return
  way.value = key
  resetPlace()
  pointList.value?.scrollTo({ top: 0 })
}

function choosePoint(code: string) {
  pointCode.value = code
  sheet.value = 'none'
  preview.value = undefined
}

function openSheet() {
  preview.value = undefined
  sheet.value = 'list'
}

function useManualPoint() {
  manualPoint.value = true
  sheet.value = 'none'
  resetAddressStatus()
}

function retryPoints() {
  if (!city.value) return
  resetAddressStatus()
  void loadPoints(city.value)
}

// Пункт, выбранный на карте, прокручиваем в списке.
watch(pointCode, async (code) => {
  await nextTick()
  if (code) pointList.value?.querySelector(`[data-code="${CSS.escape(code)}"]`)?.scrollIntoView({ block: 'nearest' })
})

function selectAddress(value: string | null) {
  address.value = value ?? ''
  const match = suggestions.value.find(item => item.value === value)
  if (!match) return
  confirmedAddress = match.value
  addressMenu.value = false
  suggestions.value = []
  if (match.lat !== undefined && match.lon !== undefined && (mode.value === 'point' || mode.value === 'courier')) {
    resetAddressStatus()
    addressLocations.value[mode.value] = { value: match.value, coordinates: [match.lat, match.lon] }
  }
}

async function pickAddress([lat, lon]: LatLon) {
  if (!city.value || (mode.value !== 'point' && mode.value !== 'courier')) return
  const request = ++addressRequest
  const forCity = city.value
  const forMode = mode.value
  addressStatus.value = 'loading'
  try {
    await api.get<void>('/api/v1/account/csrf/')
    if (request !== addressRequest) return
    const [found] = await api.request<Address[]>(`${base}geolocate/`, {
      method: 'POST', body: { ...location(forCity), lat, lon },
    })
    if (request !== addressRequest || forMode !== mode.value) return
    if (found) {
      confirmedAddress = found.value
      address.value = found.value
      addressLocations.value[forMode] = { value: found.value, coordinates: [lat, lon] }
    }
    addressStatus.value = found ? 'idle' : 'failed'
  } catch {
    if (request === addressRequest) addressStatus.value = 'failed'
  }
}

const sheetOpen = computed({
  get: () => sheet.value !== 'none',
  set: (value: boolean) => { if (!value) sheet.value = 'none' },
})
const wayError = computed(() => props.errors['delivery.method'] || props.errors['delivery.provider'])
</script>

<template>
  <div class="delivery-picker">
    <template v-if="deliveryEnabled">
      <div class="delivery-city-row">
        <v-autocomplete
          v-model:search="cityQuery"
          class="delivery-city"
          :model-value="city"
          :items="cities"
          :item-title="cityTitle"
          item-value="city_guid"
          return-object
          no-filter
          clearable
          label="Город"
          name="city"
          autocomplete="address-level2"
          prepend-inner-icon="mdi-map-marker-outline"
          :loading="citiesStatus === 'loading'"
          no-data-text="Начните вводить название города"
          :error-messages="errors['delivery.city_guid'] || errors['delivery.city']"
          @update:model-value="chooseCity"
        />
        <v-btn-toggle
          :model-value="country"
          mandatory
          divided
          variant="outlined"
          color="primary"
          class="delivery-countries"
          aria-label="Страна доставки"
          @update:model-value="chooseCountry"
        >
          <v-btn v-for="item in DELIVERY_COUNTRIES" :key="item.code" :value="item.code" :aria-label="item.name">{{ item.code }}</v-btn>
        </v-btn-toggle>
      </div>
      <p v-if="citiesStatus === 'failed'" class="text-error mb-3" role="status">Не удалось загрузить список городов. Попробуйте ещё раз.</p>
      <p v-else-if="!city" class="text-muted delivery-hint">Выберите город: покажем способы получения, сроки и примерную стоимость.</p>
    </template>

    <div v-if="ways.length" :id="`${uid}-ways`" class="ways" role="radiogroup" aria-label="Способ получения">
      <button
        v-for="item in ways"
        :key="item.key"
        type="button"
        role="radio"
        class="way"
        :aria-checked="item.key === way"
        @click="chooseWay(item.key)"
      >
        <span class="way-mark" aria-hidden="true" />
        <span class="way-text">
          <span class="way-line">
            <strong>{{ item.title }}</strong>
            <span class="way-price">{{ item.price }}</span>
          </span>
          <span v-if="item.note" class="way-note">{{ item.note }}</span>
        </span>
      </button>
    </div>
    <p v-if="wayError" class="text-error field-error" role="alert">{{ wayError }}</p>

    <template v-if="mode === 'point' || mode === 'courier'">
      <div v-if="waitingForPoints" class="mt-4" role="status">
        <v-progress-linear indeterminate color="primary" />
        <p class="text-muted mt-2">Загружаем пункты выдачи…</p>
      </div>

      <!-- Компьютер: список и карта пунктов прямо в шаге. -->
      <div v-else-if="inlinePoints" class="points-inline" :class="{ 'points-inline--map': !!mapsKey && mapPoints.length }">
        <div class="points-box">
          <v-text-field
            v-model="pointQuery"
            type="search"
            :label="`Поиск пункта ${carrier?.name ?? ''}`"
            prepend-inner-icon="mdi-magnify"
            hide-details
            clearable
            class="points-search"
          />
          <ul v-if="visiblePoints.length" ref="pointList" class="point-list" :aria-label="`Пункты выдачи ${carrier?.name ?? ''}`">
            <li v-for="point in visiblePoints" :key="point.code">
              <button type="button" class="point-option" :data-code="point.code" :aria-pressed="point.code === pointCode" @click="choosePoint(point.code)">
                <strong>{{ point.address }}</strong>
                <span v-if="point.work_time" class="text-muted">{{ point.work_time }}</span>
              </button>
            </li>
          </ul>
          <p v-else class="point-list point-list--empty text-muted" role="status">По этому запросу пунктов нет.</p>
        </div>
        <CheckoutDeliveryMap
          v-if="mapsKey && mapPoints.length"
          :key="`${city?.city_guid}-${carrierKey}-points`"
          class="points-map"
          :api-key="mapsKey"
          :center="center"
          :points="mapPoints"
          :selected="pointCode"
          :label="`Карта пунктов выдачи ${carrier?.name ?? ''}`"
          @select="choosePoint"
        />
      </div>

      <!-- Телефон: пункт выбирают на отдельном экране. -->
      <v-btn
        v-else-if="usesPointList && !selectedPoint"
        block
        size="x-large"
        variant="outlined"
        color="primary-darken"
        prepend-icon="mdi-map-marker-outline"
        class="points-open"
        @click="openSheet"
      >
        Выбрать пункт выдачи
      </v-btn>

      <template v-else-if="!usesPointList">
        <p v-if="mode === 'point'" class="text-muted mt-4 mb-3" role="status">
          {{ pointsStatus === 'failed'
            ? 'Не удалось загрузить пункты выдачи.'
            : manualPoint ? 'Укажите адрес удобного пункта — менеджер его проверит.' : `У ${carrier?.name ?? 'этой ТК'} в списке нет пунктов в этом городе. Укажите адрес удобного пункта — менеджер его проверит.` }}
        </p>
        <div class="address-fields" :class="{ 'address-fields--courier': mode === 'courier' }">
          <v-combobox
            v-model:search="address"
            v-model:menu="addressMenu"
            :model-value="address"
            :items="suggestions.map(item => item.value)"
            :label="mode === 'point' ? 'Адрес пункта выдачи' : 'Улица и дом'"
            :name="mode === 'point' ? 'point_address' : 'address'"
            autocomplete="street-address"
            prepend-inner-icon="mdi-home-outline"
            :hint="showAddressMap ? 'Начните вводить адрес или отметьте дом на карте' : 'Начните вводить адрес и выберите подсказку'"
            persistent-hint
            no-filter
            hide-no-data
            :error-messages="mode === 'point' ? errors['delivery.point_address'] : errors['delivery.address']"
            @update:model-value="selectAddress"
          />
          <v-text-field
            v-if="mode === 'courier'"
            v-model="flat"
            label="Квартира или офис"
            name="flat"
            autocomplete="address-line2"
            maxlength="50"
            hint="Например, 12 или офис 305"
            persistent-hint
          />
        </div>
        <p v-if="addressStatus === 'loading'" class="mt-2" role="status">Определяем адрес…</p>
        <p v-if="addressStatus === 'failed'" class="text-error mt-2" role="status">
          Не удалось определить адрес в выбранном городе. Введите его вручную.
        </p>
        <CheckoutDeliveryMap
          v-if="showAddressMap && mapsKey && city"
          :key="`${city.city_guid}-${mode}-address`"
          class="address-map"
          :api-key="mapsKey"
          :center="center"
          :address-position="addressPosition"
          label="Карта адреса доставки"
          @pick="pickAddress"
        />
      </template>

      <div v-if="usesPointList && selectedPoint && !waitingForPoints" class="point-selected" role="status">
        <v-icon icon="mdi-check-circle" color="success" size="22" />
        <span class="point-selected-text">
          <strong>{{ carrier?.name }}: {{ selectedPoint.address }}</strong>
          <span v-if="selectedPoint.work_time" class="text-muted">{{ selectedPoint.work_time }}</span>
        </span>
        <v-btn v-if="!inlinePoints" variant="text" size="small" color="primary-darken" @click="openSheet">Сменить</v-btn>
      </div>
      <p v-if="errors['delivery.point_code']" class="text-error field-error" role="alert">{{ errors['delivery.point_code'] }}</p>

      <div v-if="mode === 'point' && !waitingForPoints" class="d-flex flex-wrap ga-2 mt-2">
        <v-btn v-if="usesPointList && inlinePoints" type="button" variant="text" size="small" color="primary-darken" @click="useManualPoint">
          Нужного пункта нет в списке
        </v-btn>
        <v-btn v-if="!usesPointList && carrierPoints.length" type="button" variant="text" size="small" color="primary-darken" @click="manualPoint = false">
          Выбрать пункт из списка
        </v-btn>
        <v-btn v-if="pointsStatus === 'failed'" type="button" variant="text" size="small" color="primary-darken" @click="retryPoints">
          Загрузить пункты ещё раз
        </v-btn>
      </div>
    </template>

    <p v-if="mode === 'pickup' && pickup" class="pickup-info">Забрать заказ: {{ pickup.address }}</p>
    <p v-if="errors['delivery.form']" class="text-error mt-2" role="alert">{{ errors['delivery.form'] }}</p>

    <v-dialog v-model="sheetOpen" fullscreen transition="dialog-bottom-transition" :scrim="false">
      <v-card class="sheet" :aria-label="`Пункты выдачи ${carrier?.name ?? ''}`">
        <div class="sheet-head">
          <v-btn icon="mdi-arrow-left" variant="text" aria-label="Назад к оформлению" @click="sheet = 'none'" />
          <div class="sheet-title">
            <strong>Пункты {{ carrier?.name }}</strong>
            <span class="text-muted">{{ city?.name }}, {{ pointsCount(carrierPoints.length) }}</span>
          </div>
        </div>
        <div class="sheet-tools">
          <v-text-field v-model="pointQuery" type="search" label="Улица или район" prepend-inner-icon="mdi-magnify" hide-details clearable />
          <v-btn-toggle v-model="sheet" mandatory class="sheet-modes" aria-label="Вид">
            <v-btn value="list">Списком</v-btn>
            <v-btn value="map" :disabled="!mapsKey || !mapPoints.length">На карте</v-btn>
          </v-btn-toggle>
        </div>
        <div v-if="sheet === 'list'" class="sheet-list">
          <ul v-if="visiblePoints.length" class="point-list point-list--sheet" :aria-label="`Пункты выдачи ${carrier?.name ?? ''}`">
            <li v-for="point in visiblePoints" :key="point.code">
              <button type="button" class="point-option point-option--row" :aria-pressed="point.code === pointCode" @click="choosePoint(point.code)">
                <span class="point-option-text">
                  <strong>{{ point.address }}</strong>
                  <span v-if="point.work_time" class="text-muted">{{ point.work_time }}</span>
                </span>
                <span class="point-option-action">{{ point.code === pointCode ? 'Выбран' : 'Выбрать' }}</span>
              </button>
            </li>
          </ul>
          <p v-else class="text-muted pa-4" role="status">По этому запросу пунктов нет.</p>
          <v-btn variant="text" color="primary-darken" class="ma-2" @click="useManualPoint">Нужного пункта нет в списке</v-btn>
        </div>
        <div v-else class="sheet-map">
          <CheckoutDeliveryMap
            v-if="mapsKey"
            :key="`${city?.city_guid}-${carrierKey}-sheet`"
            :api-key="mapsKey"
            :center="center"
            :points="mapPoints"
            :selected="preview ?? pointCode"
            :label="`Карта пунктов выдачи ${carrier?.name ?? ''}`"
            @select="preview = $event"
          />
          <div v-if="previewPoint" class="sheet-preview" role="status">
            <strong>{{ previewPoint.address }}</strong>
            <span v-if="previewPoint.work_time" class="text-muted">{{ previewPoint.work_time }}</span>
            <v-btn color="primary" size="large" block class="mt-3" @click="choosePoint(previewPoint.code)">Забрать здесь</v-btn>
          </div>
        </div>
      </v-card>
    </v-dialog>
  </div>
</template>

<style scoped>
.delivery-city-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 0 10px;
}

.delivery-city {
  flex: 1 1 240px;
  min-width: 0;
}

.delivery-countries {
  height: 48px;
  margin-bottom: 12px;
}

.delivery-countries :deep(.v-btn) {
  min-width: 52px;
  height: 48px;
  font-weight: 650;
}

.delivery-hint {
  margin: -4px 0 12px;
  font-size: 0.875rem;
}

.ways {
  display: grid;
  overflow: hidden;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
}

.way {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  width: 100%;
  padding: 13px 14px;
  text-align: start;
  transition: background-color 0.15s;
}

.way + .way {
  border-top: 1px solid rgb(var(--v-border-color));
}

.way:hover {
  background: rgba(var(--v-theme-primary), 0.04);
}

.way[aria-checked='true'] {
  background: rgba(var(--v-theme-primary), 0.08);
}

.way:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: -2px;
}

.way-mark {
  flex: none;
  width: 20px;
  height: 20px;
  margin-top: 1px;
  border: 2px solid rgb(var(--v-border-color));
  border-radius: 50%;
}

.way[aria-checked='true'] .way-mark {
  border-color: rgb(var(--v-theme-primary));
  box-shadow: inset 0 0 0 4px rgb(var(--v-theme-surface)), inset 0 0 0 10px rgb(var(--v-theme-primary));
}

.way-text {
  display: grid;
  flex: 1;
  gap: 2px;
  min-width: 0;
}

.way-line {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}

.way-price {
  flex: none;
  font-weight: 750;
  white-space: nowrap;
}

.way-note {
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
}

.field-error {
  margin-top: 6px;
  font-size: 0.8125rem;
  font-weight: 600;
}

.points-inline {
  display: grid;
  gap: 12px;
  margin-top: 16px;
  --points-height: 380px;
}

.points-inline--map {
  grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
}

.points-box {
  display: flex;
  flex-direction: column;
  height: var(--points-height);
  overflow: hidden;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
}

.points-search {
  flex: none;
}

.points-search :deep(.v-field__outline) {
  display: none;
}

.points-box .point-list {
  flex: 1;
  min-height: 0;
  border: 0;
  border-top: 1px solid rgb(var(--v-border-color));
  border-radius: 0;
}

.points-map {
  --delivery-map-height: var(--points-height);
}

.point-list {
  margin: 0;
  overflow: auto;
  list-style: none;
  padding: 0;
}

.point-list li + li {
  border-top: 1px solid rgb(var(--v-border-color));
}

.point-option {
  display: flex;
  flex-direction: column;
  gap: 2px;
  width: 100%;
  padding: 12px 14px;
  font-size: 0.875rem;
  text-align: start;
}

.point-option:hover,
.point-option[aria-pressed='true'] {
  background: rgba(var(--v-theme-primary), 0.08);
}

.point-option[aria-pressed='true'] {
  box-shadow: inset 3px 0 0 rgb(var(--v-theme-primary));
}

.point-option:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: -2px;
}

.point-list--empty {
  padding: 12px;
}

.points-open {
  margin-top: 14px;
  border-style: dashed;
  letter-spacing: normal;
}

.point-selected {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  margin-top: 12px;
  padding: 12px 14px;
  border-radius: 12px;
  background: rgba(var(--v-theme-success), 0.1);
}

.point-selected-text {
  display: grid;
  flex: 1;
  gap: 2px;
  min-width: 0;
  font-size: 0.875rem;
}

.address-fields {
  display: grid;
  gap: 12px;
  margin-top: 16px;
}

.address-map {
  margin-top: 12px;
  --delivery-map-height: 260px;
}

.pickup-info {
  margin-top: 12px;
  padding: 12px 14px;
  border-radius: 12px;
  background: rgb(var(--v-theme-chip));
  font-size: 0.875rem;
}

.sheet {
  display: flex;
  flex-direction: column;
  height: 100%;
  border-radius: 0 !important;
}

.sheet-head {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 8px 6px 4px;
  border-bottom: 1px solid rgb(var(--v-border-color));
}

.sheet-title {
  display: grid;
  font-size: 0.8125rem;
}

.sheet-title strong {
  font-size: 1rem;
}

.sheet-tools {
  display: grid;
  gap: 10px;
  padding: 12px 16px;
}

.sheet-modes {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  height: 40px;
}

.sheet-modes :deep(.v-btn) {
  height: 40px !important;
  letter-spacing: normal;
}

.sheet-list {
  flex: 1;
  overflow: auto;
  border-top: 1px solid rgb(var(--v-border-color));
}

.point-option--row {
  flex-direction: row;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  font-size: 0.9375rem;
}

.point-option-text {
  display: grid;
  flex: 1;
  gap: 2px;
  min-width: 0;
}

.point-option-text .text-muted {
  font-size: 0.8125rem;
}

.point-option-action {
  flex: none;
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.8125rem;
  font-weight: 650;
}

.sheet-map {
  position: relative;
  flex: 1;
  --delivery-map-height: 100%;
}

.sheet-map :deep(.delivery-map-wrap),
.sheet-map :deep(.delivery-map) {
  height: 100%;
  border-radius: 0;
  border: 0;
}

.sheet-preview {
  position: absolute;
  right: 12px;
  bottom: max(12px, env(safe-area-inset-bottom));
  left: 12px;
  z-index: 2;
  display: grid;
  gap: 2px;
  padding: 16px;
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.18);
}

@media (min-width: 600px) {
  .address-fields--courier {
    grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
  }
}
</style>
