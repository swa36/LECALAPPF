<script setup lang="ts">
import type { components } from '~/types/api'
import { DELIVERY_COUNTRIES, type CheckoutDelivery, type DeliveryCountry } from '~/utils/checkout'
import {
  carriersFor, cheapestTariffs, courierAddress, mappablePoints, pickCarrier, pointsCount, tariffLabel,
  type DeliveryMode, type LatLon,
} from '~/utils/points'

type City = components['schemas']['City']
type Point = components['schemas']['Point']
type Address = components['schemas']['Address']
type Carrier = components['schemas']['Carrier']
type Tariff = components['schemas']['Tariff']
type Quote = { status: 'loading' | 'ready' | 'failed', best: Record<string, Tariff> }

const props = defineProps<{ errors: Record<string, string>, carriers: Carrier[], mapsKey: string | null }>()
const delivery = defineModel<CheckoutDelivery>({ required: true })
/** Примерная стоимость выбранной ТК: undefined — ещё считается или город не выбран, null — уточнит менеджер. */
const estimate = defineModel<Tariff | null | undefined>('estimate')

const api = useStorefrontApi()
const base = '/api/v1/delivery/'
const uid = useId()

const modes = computed(() => (['point', 'courier'] as const).filter(item => carriersFor(props.carriers, item).length))
const mode = ref<DeliveryMode>(modes.value[0] ?? 'point')
const modeCarriers = computed(() => carriersFor(props.carriers, mode.value))
const carrierKey = ref(pickCarrier(modeCarriers.value))
const carrier = computed(() => props.carriers.find(item => item.key === carrierKey.value))

const country = ref<DeliveryCountry>('RU')
const city = ref<City | null>(null)
const cityQuery = ref('')
const cities = ref<City[]>([])
const citiesStatus = ref<'idle' | 'loading' | 'failed'>('idle')

const points = ref<Point[]>([])
const pointsStatus = ref<'idle' | 'loading' | 'failed'>('idle')
const pointCode = ref<string>()
const pointQuery = ref<string | null>('')
const manualPoint = ref(false)
const pointList = useTemplateRef<HTMLElement>('pointList')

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
const quote = computed(() => quotes.value[mode.value])
const tariff = computed(() => carrierKey.value ? quote.value?.best[carrierKey.value] : undefined)

const carrierPoints = computed(() => points.value.filter(point => point.provider === carrierKey.value))
const usesPointList = computed(() => mode.value === 'point' && !manualPoint.value && carrierPoints.value.length > 0)
const visiblePoints = computed(() => {
  const query = pointQuery.value?.trim().toLocaleLowerCase('ru') ?? ''
  return carrierPoints.value.filter(point => point.address.toLocaleLowerCase('ru').includes(query))
})
const mapPoints = computed(() => mappablePoints(visiblePoints.value))
const selectedPoint = computed(() => carrierPoints.value.find(point => point.code === pointCode.value))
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
  const location = addressLocations.value[mode.value]
  return location?.value === address.value ? location.coordinates : undefined
})
const showMap = computed(() => !!props.mapsKey && (usesPointList.value ? mapPoints.value.length > 0 : true))
const waitingForPoints = computed(() => mode.value === 'point' && pointsStatus.value === 'loading')

watch(modeCarriers, (list) => { carrierKey.value = pickCarrier(list, carrierKey.value) })

watchEffect(() => {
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
})

function cityTitle(item: City) {
  return item.region ? `${item.name}, ${item.region}` : item.name
}

/** Город в запросах к API доставки: зарубежный ApiShip ищет по стране и названию. */
function location(item: City) {
  return { country: item.country, city_guid: item.city_guid, city: item.name }
}

function carrierHint(item: Carrier) {
  if (!city.value) return ''
  const price = quote.value?.status === 'loading' ? 'Считаем стоимость…' : tariffLabel(quote.value?.best[item.key])
  if (mode.value !== 'point' || pointsStatus.value !== 'idle') return price
  const count = points.value.filter(point => point.provider === item.key).length
  return [price, count ? pointsCount(count) : 'нет пунктов в списке'].join(' · ')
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

watch([city, mode], ([value, forMode]) => {
  if (value) void loadQuote(value, forMode)
})

let addressRequest = 0
function resetAddressStatus() {
  addressRequest++
  addressStatus.value = 'idle'
}

function chooseCity(value: City | null) {
  pointRequest++
  quoteRequest++
  city.value = value
  citiesStatus.value = 'idle'
  points.value = []
  pointsStatus.value = 'idle'
  quotes.value = {}
  pointCode.value = undefined
  pointQuery.value = ''
  manualPoint.value = false
  courierStreet.value = ''
  flat.value = ''
  pickupAddress.value = ''
  addressLocations.value = {}
  suggestions.value = []
  confirmedAddress = ''
  resetAddressStatus()
  if (value) void loadPoints(value)
}

function chooseCountry(value: DeliveryCountry) {
  if (value === country.value) return
  country.value = value
  cityQuery.value = ''
  cities.value = []
  chooseCity(null)
}

function chooseCarrier(key: string) {
  if (key === carrierKey.value) return
  carrierKey.value = key
  pointList.value?.scrollTo({ top: 0 })
  pointCode.value = undefined
  pointQuery.value = ''
  manualPoint.value = false
  resetAddressStatus()
}

function toggleManualPoint() {
  manualPoint.value = !manualPoint.value
  resetAddressStatus()
}

function retryPoints() {
  if (!city.value) return
  resetAddressStatus()
  void loadPoints(city.value)
}

watch(mode, resetAddressStatus)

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
  if (match.lat !== undefined && match.lon !== undefined) {
    resetAddressStatus()
    addressLocations.value[mode.value] = { value: match.value, coordinates: [match.lat, match.lon] }
  }
}

async function pickAddress([lat, lon]: LatLon) {
  if (!city.value) return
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
</script>

<template>
  <div class="delivery-picker">
    <div :id="`${uid}-country-label`" class="delivery-label">Страна доставки</div>
    <v-btn-toggle
      :model-value="country"
      mandatory
      divided
      variant="outlined"
      color="primary"
      class="delivery-modes mb-4"
      :aria-labelledby="`${uid}-country-label`"
      @update:model-value="chooseCountry"
    >
      <v-btn v-for="item in DELIVERY_COUNTRIES" :key="item.code" :value="item.code">{{ item.name }}</v-btn>
    </v-btn-toggle>
    <v-autocomplete
      v-model:search="cityQuery"
      :model-value="city"
      :items="cities"
      :item-title="cityTitle"
      item-value="city_guid"
      return-object
      no-filter
      clearable
      label="Город доставки"
      name="city"
      autocomplete="address-level2"
      prepend-inner-icon="mdi-map-marker-outline"
      :loading="citiesStatus === 'loading'"
      no-data-text="Начните вводить название города"
      :error-messages="errors['delivery.city_guid'] || errors['delivery.city']"
      @update:model-value="chooseCity"
    />
    <p v-if="citiesStatus === 'failed'" class="text-error mb-3" role="status">Не удалось загрузить список городов. Попробуйте ещё раз.</p>

    <template v-if="city">
      <v-btn-toggle
        v-if="modes.length > 1"
        v-model="mode"
        mandatory
        divided
        variant="outlined"
        color="primary"
        class="delivery-modes mb-4"
        aria-label="Способ доставки"
      >
        <v-btn value="point" prepend-icon="mdi-storefront-outline">В пункт выдачи</v-btn>
        <v-btn value="courier" prepend-icon="mdi-truck-outline">Курьером до двери</v-btn>
      </v-btn-toggle>

      <div :id="`${uid}-carriers-label`" class="delivery-label">Транспортная компания</div>
      <div class="carriers mb-4" role="radiogroup" :aria-labelledby="`${uid}-carriers-label`">
        <button
          v-for="item in modeCarriers"
          :key="item.key"
          type="button"
          role="radio"
          class="carrier"
          :aria-checked="item.key === carrierKey"
          @click="chooseCarrier(item.key)"
        >
          <v-icon :icon="item.key === carrierKey ? 'mdi-radiobox-marked' : 'mdi-radiobox-blank'" size="20" class="carrier-mark" />
          <span class="carrier-text">
            <strong>{{ item.name }}</strong>
            <span class="text-muted">{{ carrierHint(item) }}</span>
          </span>
        </button>
      </div>
      <p v-if="errors['delivery.provider']" class="text-error mb-3" role="alert">{{ errors['delivery.provider'] }}</p>

      <div v-if="waitingForPoints" class="mb-4" role="status">
        <v-progress-linear indeterminate color="primary" />
        <p class="text-muted mt-2">Загружаем пункты выдачи…</p>
      </div>
      <div v-else class="delivery-layout" :class="{ 'delivery-layout--split': showMap, 'delivery-layout--points': usesPointList }">
        <div class="delivery-controls">
          <template v-if="usesPointList">
            <v-text-field
              v-model="pointQuery"
              type="search"
              :label="`Поиск пункта ${carrier?.name ?? ''}`"
              prepend-inner-icon="mdi-magnify"
              hint="Улица или район"
              clearable
            />
            <ul v-if="visiblePoints.length" ref="pointList" class="point-list" :aria-label="`Пункты выдачи ${carrier?.name ?? ''}`">
              <li v-for="point in visiblePoints" :key="point.code">
                <button
                  type="button"
                  class="point-option"
                  :data-code="point.code"
                  :aria-pressed="point.code === pointCode"
                  @click="pointCode = point.code"
                >
                  <strong>{{ point.address }}</strong>
                  <span v-if="point.work_time" class="text-muted">{{ point.work_time }}</span>
                </button>
              </li>
            </ul>
            <p v-else class="point-list point-list--empty text-muted" role="status">По этому запросу пунктов нет.</p>
          </template>

          <template v-else>
            <p v-if="mode === 'point' && !carrierPoints.length" class="text-muted mb-3" role="status">
              {{ pointsStatus === 'failed'
                ? 'Не удалось загрузить пункты выдачи.'
                : `У ${carrier?.name ?? 'этой ТК'} в списке нет пунктов в этом городе.` }}
              Укажите адрес удобного пункта — менеджер его проверит.
            </p>
            <v-combobox
              v-model:search="address"
              v-model:menu="addressMenu"
              :model-value="address"
              :items="suggestions.map(item => item.value)"
              :label="mode === 'point' ? 'Адрес пункта выдачи' : 'Улица и дом'"
              :name="mode === 'point' ? 'point_address' : 'address'"
              autocomplete="street-address"
              prepend-inner-icon="mdi-home-outline"
              :hint="showMap ? 'Начните вводить адрес или отметьте дом на карте' : 'Начните вводить адрес и выберите подсказку'"
              persistent-hint
              no-filter
              hide-no-data
              :error-messages="mode === 'point' ? errors['delivery.point_address'] : errors['delivery.address']"
              @update:model-value="selectAddress"
            />
            <v-text-field
              v-if="mode === 'courier'"
              v-model="flat"
              class="mt-3"
              label="Квартира или офис"
              name="flat"
              autocomplete="address-line2"
              maxlength="50"
              hint="Например, 12 или офис 305"
              persistent-hint
            />
            <p v-if="addressStatus === 'loading'" class="mt-2" role="status">Определяем адрес…</p>
            <p v-if="addressStatus === 'failed'" class="text-error mt-2" role="status">
              Не удалось определить адрес в выбранном городе. Введите его вручную.
            </p>
          </template>
        </div>

        <div v-if="showMap && mapsKey" class="delivery-map-panel">
          <CheckoutDeliveryMap
            :key="`${city.city_guid}-${mode}-${usesPointList ? 'points' : 'address'}`"
            :api-key="mapsKey"
            :center="center"
            :points="usesPointList ? mapPoints : undefined"
            :selected="pointCode"
            :address-position="addressPosition"
            :label="usesPointList ? `Карта пунктов выдачи ${carrier?.name ?? ''}` : 'Карта адреса доставки'"
            @select="pointCode = $event"
            @pick="pickAddress"
          />
        </div>
      </div>

      <template v-if="usesPointList && !waitingForPoints">
        <div v-if="selectedPoint" class="point-selected mt-3" role="status">
          <v-icon icon="mdi-check-circle" color="success" size="20" />
          <span><strong>Пункт выдачи:</strong> {{ selectedPoint.address }}<template v-if="selectedPoint.work_time"><br><span class="text-muted">{{ selectedPoint.work_time }}</span></template></span>
        </div>
        <p v-else-if="showMap" class="text-muted mt-3">Выберите пункт в списке или на карте.</p>
        <p v-if="errors['delivery.point_code']" class="text-error mt-2" role="alert">{{ errors['delivery.point_code'] }}</p>
      </template>
      <div v-if="mode === 'point' && !waitingForPoints" class="d-flex flex-wrap ga-2 mt-2">
        <v-btn v-if="carrierPoints.length" type="button" variant="text" size="small" @click="toggleManualPoint">
          {{ usesPointList ? 'Нужного пункта нет в списке' : 'Выбрать пункт из списка' }}
        </v-btn>
        <v-btn v-if="pointsStatus === 'failed'" type="button" variant="text" size="small" @click="retryPoints">
          Загрузить пункты ещё раз
        </v-btn>
      </div>
    </template>
    <p v-else-if="citiesStatus !== 'failed'" class="text-muted">Выберите город — покажем транспортные компании, пункты выдачи и примерную стоимость.</p>
    <p v-if="errors['delivery.form']" class="text-error mt-2" role="alert">{{ errors['delivery.form'] }}</p>
  </div>
</template>

<style scoped>
.delivery-label {
  margin-bottom: 8px;
  font-weight: 650;
}

.delivery-modes {
  flex-wrap: wrap;
  height: auto;
}

.delivery-modes :deep(.v-btn) {
  min-height: 44px;
  padding-inline: 18px;
  font-size: 0.95rem;
  letter-spacing: normal;
  text-transform: none;
}

.carriers {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 8px;
}

.carrier {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 12px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
  text-align: start;
  transition: border-color 0.15s, background-color 0.15s;
}

.carrier:hover {
  background: rgba(var(--v-theme-primary), 0.05);
}

.carrier[aria-checked='true'] {
  border-color: rgb(var(--v-theme-primary));
  background: rgba(var(--v-theme-primary), 0.08);
}

.carrier:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: 2px;
}

.carrier-mark {
  flex: none;
  margin-top: 1px;
  color: rgb(var(--v-theme-primary));
}

.carrier-text {
  display: grid;
  gap: 2px;
  font-size: 0.9rem;
}

.delivery-layout {
  display: grid;
  gap: 16px;
  align-items: start;
}

.delivery-controls,
.delivery-map-panel {
  min-width: 0;
}

.point-list {
  max-height: 340px;
  overflow: auto;
  list-style: none;
  padding: 0;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
}

.point-list li + li {
  border-top: 1px solid rgb(var(--v-border-color));
}

.point-option {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  padding: 12px;
  text-align: start;
}

.point-option:hover,
.point-option[aria-pressed='true'] {
  background: rgba(var(--v-theme-primary), 0.1);
}

.point-option[aria-pressed='true'] {
  box-shadow: inset 3px 0 0 rgb(var(--v-theme-primary));
}

.point-option:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: -2px;
}

.point-selected {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(var(--v-theme-success), 0.08);
}

.point-list--empty {
  padding: 12px;
}

@media (min-width: 900px) {
  .delivery-layout--split {
    grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
  }

  /* Поиск со списком и карта пунктов — одной высоты: список растягивается, карта берёт ту же высоту. */
  .delivery-layout--points.delivery-layout--split {
    --points-height: 480px;
  }

  .delivery-layout--points.delivery-layout--split .delivery-controls {
    display: flex;
    flex-direction: column;
    height: var(--points-height);
  }

  .delivery-layout--points.delivery-layout--split .delivery-controls > .v-input {
    flex: 0 0 auto;
  }

  .delivery-layout--points.delivery-layout--split .point-list {
    flex: 1;
    min-height: 0;
    max-height: none;
    margin: 0;
  }

  .delivery-layout--points.delivery-layout--split .delivery-map-panel {
    --delivery-map-height: var(--points-height);
  }
}

@media (max-width: 899px) {
  /* На телефоне сначала карта пунктов — по ней быстрее найти ближайший. */
  .delivery-layout--points .delivery-map-panel {
    order: -1;
  }
}
</style>
