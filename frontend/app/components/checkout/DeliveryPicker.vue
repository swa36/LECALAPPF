<script setup lang="ts">
import type { components } from '~/types/api'
import type { CheckoutDelivery } from '~/utils/checkout'
import { formatCartPrice } from '~/utils/cart'

type City = components['schemas']['City']
type Tariff = components['schemas']['Tariff']
type Point = components['schemas']['Point']
type Address = components['schemas']['Address']

const props = defineProps<{ mapsKey: string | null, errors: Record<string, string>, goodsTotal: number }>()
const delivery = defineModel<CheckoutDelivery>({ required: true })
const price = defineModel<number>('price', { required: true })

const api = useStorefrontApi()
const deliveryUrl = '/api/v1/delivery/'
const unavailable = 'Расчёт доставки временно недоступен. Выберите самовывоз или попробуйте позже.'

const cityQuery = ref('')
const cities = ref<City[]>([])
const city = ref<City | null>(null)
const tariffs = ref<Tariff[]>([])
const tariffsLoading = ref(false)
const points = ref<Point[]>([])
const pointsLoading = ref(false)
const addressQuery = ref('')
const addresses = ref<string[]>([])
const message = ref('')

// У служб один и тот же id тарифа бывает и для курьера, и для пункта выдачи.
function tariffKey(item: Pick<Tariff, 'id' | 'to_point'>) {
  return `${item.to_point ? 'point' : 'courier'}:${item.id}`
}
const selectedKey = computed(() => delivery.value.tariff_id === undefined
  ? null
  : tariffKey({ id: delivery.value.tariff_id, to_point: delivery.value.method === 'point' }))
const tariff = computed(() => tariffs.value.find(item => tariffKey(item) === selectedKey.value))
const tariffPoints = computed(() => tariff.value ? points.value.filter(point => point.provider === tariff.value!.provider) : [])
const courierTariffs = computed(() => tariffs.value.filter(item => !item.to_point))
const pointTariffs = computed(() => tariffs.value.filter(item => item.to_point))

function cityTitle(item: City) {
  return item.region ? `${item.name}, ${item.region}` : item.name
}

function debounce(action: () => void, ms = 300) {
  let timer: ReturnType<typeof setTimeout> | undefined
  return () => {
    clearTimeout(timer)
    timer = setTimeout(action, ms)
  }
}

// Подсказки городов (DaData) недоступны — без города доставку не выбрать, предлагаем самовывоз.
const CITIES_UNAVAILABLE = 'Доставку сейчас не рассчитать, выберите самовывоз или напишите нам.'

const searchCities = debounce(async () => {
  const q = cityQuery.value.trim()
  if (q.length < 2 || (city.value && q === cityTitle(city.value))) return
  try {
    cities.value = await api.get<City[]>(`${deliveryUrl}suggest-cities/`, { q })
    if (message.value === CITIES_UNAVAILABLE) message.value = ''
  } catch {
    cities.value = []
    message.value = CITIES_UNAVAILABLE
  }
})
watch(cityQuery, searchCities)

const searchAddresses = debounce(async () => {
  const q = addressQuery.value.trim()
  if (q.length < 3 || !city.value) return
  try {
    const found = await api.get<Address[]>(`${deliveryUrl}suggest-address/`, { city_guid: city.value.city_guid, q })
    addresses.value = found.map(item => item.value)
  } catch {
    addresses.value = []
  }
})
watch(addressQuery, () => {
  delivery.value = { ...delivery.value, address: addressQuery.value }
  searchAddresses()
})

function days(item: Tariff) {
  if (item.days_min === null && item.days_max === null) return ''
  const min = item.days_min ?? item.days_max
  const max = item.days_max ?? item.days_min
  return min === max ? `${min} дн.` : `${min}–${max} дн.`
}

async function calculate(toPoint: boolean, cityGuid: string) {
  await api.get<void>('/api/v1/account/csrf/')
  return api.request<Tariff[]>(`${deliveryUrl}calculate/`, {
    method: 'POST',
    body: { city_guid: cityGuid, to_point: toPoint } satisfies components['schemas']['Calculate'],
  })
}

let calculation = 0
async function chooseCity(value: City | null) {
  city.value = value
  tariffs.value = []
  points.value = []
  price.value = 0
  message.value = ''
  delivery.value = { method: 'courier', city: value?.name ?? '', city_guid: value?.city_guid ?? '', address: addressQuery.value }
  if (!value) return

  const current = ++calculation
  tariffsLoading.value = true
  const [courier, toPoint] = await Promise.allSettled([calculate(false, value.city_guid), calculate(true, value.city_guid)])
  if (current !== calculation) return
  tariffsLoading.value = false
  tariffs.value = [courier, toPoint].flatMap(result => result.status === 'fulfilled' ? result.value : [])
  if (!tariffs.value.length) {
    message.value = courier.status === 'rejected' || toPoint.status === 'rejected'
      ? unavailable
      : 'В этот город доставка не рассчитывается. Выберите самовывоз или свяжитесь с нами.'
  }
}

async function chooseTariff(key: string | null) {
  const item = tariffs.value.find(candidate => tariffKey(candidate) === key)
  if (!item || !city.value) return
  price.value = item.price
  delivery.value = {
    method: item.to_point ? 'point' : 'courier',
    city: city.value.name,
    city_guid: city.value.city_guid,
    tariff_id: item.id,
    address: item.to_point ? undefined : addressQuery.value,
  }
  if (item.to_point && !points.value.length) {
    pointsLoading.value = true
    try {
      points.value = await api.get<Point[]>(`${deliveryUrl}points/`, { city_guid: city.value.city_guid })
    } catch {
      message.value = 'Не удалось загрузить пункты выдачи. Попробуйте ещё раз или выберите курьера.'
    } finally {
      pointsLoading.value = false
    }
  }
}

const pointCode = computed({
  get: () => delivery.value.point_code,
  set: (code) => { delivery.value = { ...delivery.value, point_code: code } },
})

// Сумма корзины входит в расчёт тарифа: после её изменения тариф выбирают заново.
watch(() => props.goodsTotal, () => {
  if (city.value) void chooseCity(city.value)
})
</script>

<template>
  <div class="delivery-picker">
    <v-autocomplete
      v-model:search="cityQuery"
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
      no-data-text="Начните вводить название города"
      :error-messages="errors['delivery.city_guid'] || errors['delivery.city']"
      @update:model-value="chooseCity"
    />

    <v-progress-linear v-if="tariffsLoading" indeterminate color="primary" class="mb-4" />
    <v-alert v-if="message" type="warning" variant="tonal" class="mb-4" role="status">{{ message }}</v-alert>

    <v-radio-group
      v-if="tariffs.length"
      :model-value="selectedKey"
      :error-messages="errors['delivery.tariff_id']"
      @update:model-value="chooseTariff"
    >
      <p class="text-body-2 text-muted mb-2">Стоимость доставки примерная, её оплачивают перевозчику при получении.</p>
      <template v-for="group in [{ title: 'Курьером', items: courierTariffs }, { title: 'До пункта выдачи', items: pointTariffs }]" :key="group.title">
        <p v-if="group.items.length" class="tariff-group">{{ group.title }}</p>
        <v-radio v-for="item in group.items" :key="tariffKey(item)" :value="tariffKey(item)">
          <template #label>
            <span class="tariff-label">
              <span>{{ item.provider_name }}<template v-if="item.name"> — {{ item.name }}</template></span>
              <span class="text-muted">{{ days(item) }}</span>
              <strong>≈ {{ formatCartPrice(item.price) }}</strong>
            </span>
          </template>
        </v-radio>
      </template>
    </v-radio-group>

    <template v-if="delivery.method === 'point' && delivery.tariff_id !== undefined">
      <v-progress-linear v-if="pointsLoading" indeterminate color="primary" class="mb-4" />
      <template v-else-if="tariffPoints.length">
        <ClientOnly>
          <CheckoutPointsMap v-if="mapsKey" v-model="pointCode" :points="tariffPoints" :api-key="mapsKey" />
        </ClientOnly>
        <v-select
          v-model="pointCode"
          :items="tariffPoints"
          :item-title="(point: Point) => point.work_time ? `${point.address} (${point.work_time})` : point.address"
          item-value="code"
          label="Пункт выдачи"
          name="point"
          :error-messages="errors['delivery.point_code']"
        />
      </template>
      <p v-else-if="!message" class="text-muted mb-4">У этой службы нет пунктов выдачи в выбранном городе.</p>
    </template>

    <v-combobox
      v-if="delivery.method === 'courier' && delivery.tariff_id !== undefined"
      v-model:search="addressQuery"
      :model-value="delivery.address"
      :items="addresses"
      label="Адрес доставки"
      name="address"
      autocomplete="street-address"
      hint="Улица, дом, квартира или офис"
      persistent-hint
      no-filter
      :error-messages="errors['delivery.address']"
      @update:model-value="(value: string | null) => addressQuery = value ?? ''"
    />
    <p v-if="errors['delivery.form']" class="text-error mt-2" role="alert">{{ errors['delivery.form'] }}</p>
  </div>
</template>

<style scoped>
.tariff-group {
  margin: 8px 0 4px;
  font-weight: 700;
}

.tariff-label {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  align-items: baseline;
}
</style>
