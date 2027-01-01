<script setup lang="ts">
import type { components } from '~/types/api'
import { apiResponseStatus, pageErrorTitles } from '~/utils/apiError'
import { formatCartPrice } from '~/utils/cart'
import { deliveryEstimateText } from '~/utils/checkout'
import { canPayByCard, orderStatusLabel, paymentMethodLabel } from '~/utils/orders'

type Order = components['schemas']['SiteOrderDetail']

definePageMeta({ middleware: 'account' })

const route = useRoute()
const api = useStorefrontApi()
const number = computed(() => String(route.params.number ?? ''))

useSeoMeta({ title: () => `Заказ ${number.value}`, robots: 'noindex, follow' })
useHead({
  link: [{ rel: 'preconnect', href: 'https://widget.cloudpayments.ru', crossorigin: '' }],
})

const { data: order, error, refresh } = await useAsyncData(
  () => `account-order-${number.value}`,
  () => api.get<Order>(`/api/v1/orders/${encodeURIComponent(number.value)}/`),
)
if (error.value) {
  const status = apiResponseStatus(error.value)
  throw createError(status === 404 || status === 401
    ? { statusCode: 404, message: pageErrorTitles[404], fatal: true }
    : { statusCode: 503, message: pageErrorTitles[503], fatal: true })
}

const payment = useOrderPayment()
const paid = ref(false)

onMounted(() => {
  if (order.value && canPayByCard(order.value)) payment.preload()
})

async function pay() {
  const result = await payment.pay(`/api/v1/orders/${encodeURIComponent(number.value)}/payment-data/`)
  if (result === 'success') {
    paid.value = true
    await refresh()
  }
}

const deliveryPriceText = computed(() => order.value
  ? deliveryEstimateText(order.value.delivery.method, order.value.delivery_price)
  : '')

const deliveryText = computed(() => {
  const delivery = order.value?.delivery
  if (!delivery) return ''
  if (delivery.method === 'pickup') return `Самовывоз: ${delivery.address}`
  const service = [delivery.provider_name || delivery.provider, delivery.tariff_name].filter(Boolean).join(', ')
  const place = delivery.method === 'point' ? delivery.point_address : delivery.address
  return [delivery.method === 'point' ? 'Пункт выдачи' : 'Курьер', service, [delivery.city, place].filter(Boolean).join(', ')]
    .filter(Boolean).join(' — ')
})
</script>

<template>
  <section v-if="order" aria-labelledby="order-title" class="order ym-hide-content">
    <NuxtLink to="/account/" class="order-back">← Личный кабинет</NuxtLink>
    <h1 id="order-title" class="text-h5 font-weight-bold my-3">Заказ {{ order.number }}</h1>

    <v-card rounded="lg" variant="flat" border class="pa-4 pa-sm-6">
      <dl class="order-facts mb-4">
        <div><dt>Дата</dt><dd>{{ new Date(order.created_at).toLocaleString('ru-RU') }}</dd></div>
        <div><dt>Статус</dt><dd>{{ orderStatusLabel(order.status, order.payment_method) }}</dd></div>
        <div><dt>Оплата</dt><dd>{{ paymentMethodLabel(order.payment_method) }}</dd></div>
        <div><dt>Получение</dt><dd>{{ deliveryText }}</dd></div>
        <div><dt>Получатель</dt><dd>{{ order.last_name }} {{ order.first_name }}, {{ order.phone }}, {{ order.email }}</dd></div>
        <div v-if="order.organization"><dt>Организация</dt><dd>{{ order.organization }}<template v-if="order.inn">, ИНН {{ order.inn }}</template></dd></div>
        <div v-if="order.comment"><dt>Комментарий</dt><dd>{{ order.comment }}</dd></div>
      </dl>

      <ul class="order-items mb-4">
        <li v-for="(item, index) in order.items" :key="index">
          <span>{{ item.name }}<span v-if="item.article" class="text-muted"> · арт. {{ item.article }}</span></span>
          <span class="text-muted">{{ item.quantity }} × {{ formatCartPrice(item.price) }}</span>
          <strong>{{ formatCartPrice(item.line_total) }}</strong>
        </li>
      </ul>

      <div class="order-total mb-4">
        <p><span>Товары</span><span>{{ formatCartPrice(order.goods_total) }}</span></p>
        <p><span>Доставка</span><span>{{ deliveryPriceText }}</span></p>
        <p class="order-sum"><span>К оплате</span><strong>{{ formatCartPrice(order.total) }}</strong></p>
      </div>

      <v-alert v-if="paid" type="success" variant="tonal" class="mb-3" role="status">Оплата принята. Спасибо!</v-alert>
      <v-alert v-if="payment.error.value" type="error" variant="tonal" class="mb-3" role="alert">{{ payment.error.value }}</v-alert>
      <div class="d-flex flex-wrap ga-3">
        <v-btn v-if="canPayByCard(order) && !paid" color="primary" :loading="payment.pending.value" @click="pay">Оплатить</v-btn>
        <v-btn v-if="order.payment_method === 'invoice'" :href="`/api/v1/orders/${order.number}/invoice/`" prepend-icon="mdi-download" variant="tonal">
          Скачать счёт
        </v-btn>
      </div>
    </v-card>
  </section>
</template>

<style scoped>
.order-back {
  color: rgb(var(--v-theme-muted));
  text-decoration: none;
}

.order-facts {
  display: grid;
  gap: 8px;
}

.order-facts > div {
  display: grid;
  grid-template-columns: 140px 1fr;
  gap: 12px;
}

.order-facts dt {
  color: rgb(var(--v-theme-muted));
}

.order-items {
  display: grid;
  gap: 6px;
  padding: 0;
  list-style: none;
}

.order-items li {
  display: grid;
  grid-template-columns: 1fr auto auto;
  gap: 4px 16px;
  align-items: baseline;
  padding: 8px 0;
  border-bottom: 1px solid rgb(var(--v-border-color));
}

.order-total {
  display: grid;
  gap: 4px;
}

.order-total p {
  display: flex;
  justify-content: space-between;
  gap: 16px;
}

.order-sum strong {
  font-size: 1.25rem;
}

@media (max-width: 600px) {
  .order-facts > div {
    grid-template-columns: 1fr;
    gap: 0;
  }

  .order-items li {
    grid-template-columns: 1fr auto;
  }
}
</style>
