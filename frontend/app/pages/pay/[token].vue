<script setup lang="ts">
import type { components } from '~/types/api'
import { apiResponseStatus, pageErrorTitles } from '~/utils/apiError'
import { formatCartPrice } from '~/utils/cart'

type PublicOrder = components['schemas']['PublicOrder']

const route = useRoute()
const api = useStorefrontApi()
const token = computed(() => String(route.params.token ?? ''))

useSeoMeta({ title: 'Оплата заказа', robots: 'noindex, nofollow', referrer: 'no-referrer' })
useHead({
  link: [{ rel: 'preconnect', href: 'https://widget.cloudpayments.ru', crossorigin: '' }],
})
if (import.meta.server) {
  useResponseHeader('Cache-Control').value = 'private, no-store'
  useResponseHeader('X-Robots-Tag').value = 'noindex, nofollow'
}

const { data: order, error } = await useAsyncData(
  () => `pay-${token.value}`,
  () => api.get<PublicOrder>(`/api/v1/pay/${encodeURIComponent(token.value)}/`),
)
if (error.value) {
  const status = apiResponseStatus(error.value)
  throw createError(status === 404 || status === 400
    ? { statusCode: 404, message: pageErrorTitles[404], fatal: true }
    : { statusCode: 503, message: pageErrorTitles[503], fatal: true })
}

const consent = ref(false)
const consentError = ref('')
const payment = useOrderPayment()
const reportPayment = usePaymentGoal()

onMounted(() => {
  if (order.value?.status === 'new') payment.preload()
})

async function pay() {
  consentError.value = consent.value ? '' : 'Подтвердите согласие на получение чека.'
  if (consentError.value || !order.value) return
  const result = await payment.pay(`/api/v1/pay/${encodeURIComponent(token.value)}/payment-data/`)
  if (result === 'success') {
    reportPayment(order.value.number, order.value.total)
    // Та же страница «Спасибо, заказ оплачен», что после оформления. Её адрес без токена: там подключится
    // Метрика и уйдёт цель оплаты. replace убирает адрес с токеном из истории браузера.
    await navigateTo({ path: '/checkout/result/', query: { status: 'paid', number: order.value.number } }, { replace: true })
  }
}

const statusLabel = computed(() => ({ new: 'Ожидает оплаты', paid: 'Оплачен', canceled: 'Отменён' })[order.value?.status ?? 'new'])
</script>

<template>
  <v-card v-if="order" tag="section" aria-labelledby="pay-title" max-width="720" class="mx-auto pa-5 pa-sm-6 ym-hide-content" rounded="lg" variant="flat" border>
    <h1 id="pay-title" class="text-h5 font-weight-bold mb-2">Заказ {{ order.number }}</h1>
    <p class="text-muted mb-4">{{ statusLabel }}</p>

    <ul class="pay-items mb-4">
      <li v-for="(item, index) in order.items" :key="index">
        <span>{{ item.name }} × {{ item.quantity }}</span>
        <span>{{ formatCartPrice(item.price * item.quantity) }}</span>
      </li>
    </ul>
    <p class="pay-total mb-4"><span>К оплате</span><strong>{{ formatCartPrice(order.total) }}</strong></p>

    <v-alert v-if="order.status === 'paid'" type="success" variant="tonal" role="status">
      Заказ оплачен. Спасибо!
    </v-alert>
    <v-alert v-else-if="order.status === 'canceled'" type="info" variant="tonal" role="status">
      Заказ отменён. Если это ошибка, свяжитесь с нами.
    </v-alert>
    <template v-else>
      <v-checkbox
        v-model="consent"
        density="compact"
        hide-details="auto"
        label="Согласен получить кассовый чек на e-mail"
        :error-messages="consentError"
      />
      <v-alert v-if="payment.error.value" type="error" variant="tonal" class="my-3" role="alert">{{ payment.error.value }}</v-alert>
      <v-btn color="primary" size="large" class="mt-2" :loading="payment.pending.value" @click="pay">Оплатить</v-btn>
    </template>
  </v-card>
</template>

<style scoped>
.pay-items {
  display: grid;
  gap: 6px;
  padding: 0;
  list-style: none;
}

.pay-items li,
.pay-total {
  display: flex;
  justify-content: space-between;
  gap: 16px;
}

.pay-total strong {
  font-size: 1.25rem;
}
</style>
