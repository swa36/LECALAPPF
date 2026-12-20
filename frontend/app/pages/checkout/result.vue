<script setup lang="ts">
import { withoutSecretQuery } from '~/utils/metrika'

const route = useRoute()
const router = useRouter()
const { me } = useAuth()
const { load } = useCart()

useSeoMeta({ title: 'Заказ оформлен', robots: 'noindex, follow', referrer: 'no-referrer' })
if (import.meta.server) useResponseHeader('Cache-Control').value = 'private, no-store'

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const ORDER_NUMBER = /^LP-\d{6,}$/

function single(value: unknown) {
  return typeof value === 'string' ? value : ''
}

const status = computed(() => {
  const value = single(route.query.status)
  return value === 'paid' || value === 'fail' ? value : 'invoice'
})
const number = computed(() => ORDER_NUMBER.test(single(route.query.number)) ? single(route.query.number) : '')
// Токен оплаты приходит из оформления заказа через состояние приложения. Старые ссылки с ?token=
// ещё работают: токен забираем и сразу убираем из адреса, чтобы его не увидели Метрика и история браузера.
const paymentToken = useCheckoutPaymentToken()
const accountCreated = useCheckoutAccountCreated()
const token = computed(() => UUID.test(paymentToken.value) ? paymentToken.value : '')

const title = computed(() => ({
  paid: 'Спасибо, заказ оплачен',
  fail: 'Оплата не прошла',
  invoice: 'Заказ оформлен',
})[status.value])

// Заказ забрал товары из корзины: обновляем счётчик в шапке.
onMounted(() => {
  load().catch(() => undefined)
  const query = withoutSecretQuery(route.query)
  if (!query) return
  if (UUID.test(single(route.query.token))) paymentToken.value = single(route.query.token)
  void router.replace({ path: route.path, query })
})

// Кнопки без href: токена нет в разметке (её записывает Вебвизор), а /pay/ открывается полной загрузкой —
// работающий счётчик не видит адрес с токеном.
function openPayment() {
  return navigateTo(`/pay/${token.value}/`, { external: true })
}

function downloadInvoice() {
  return navigateTo(`/api/v1/pay/${token.value}/invoice/`, { external: true })
}
</script>

<template>
  <v-card tag="section" aria-labelledby="result-title" max-width="640" class="mx-auto pa-5 pa-sm-6 ym-hide-content" rounded="lg" variant="flat" border>
    <h1 id="result-title" class="text-h5 font-weight-bold mb-3">{{ title }}</h1>
    <p v-if="number" class="mb-3">Номер заказа: <strong>{{ number }}</strong></p>
    <v-alert v-if="accountCreated && me" type="info" variant="tonal" class="mb-4" role="status">
      Мы создали для вас личный кабинет и выполнили вход. Логин и пароль отправили на {{ me.email }}.
    </v-alert>

    <template v-if="status === 'paid'">
      <p class="mb-4">Мы получили оплату и отправили подтверждение на e-mail. Менеджер свяжется с вами, когда заказ будет готов к отправке.</p>
    </template>
    <template v-else-if="status === 'fail'">
      <p class="mb-4">Заказ сохранён, но оплата не завершена. Попробуйте оплатить ещё раз или свяжитесь с нами.</p>
      <v-btn v-if="token" color="primary" class="me-2 mb-2" @click="openPayment">Оплатить ещё раз</v-btn>
    </template>
    <template v-else>
      <p class="mb-4">Счёт на оплату товаров готов. Если заказ отправляется службой доставки, доставку оплачивают при получении. Письмо с деталями заказа отправлено на e-mail.</p>
      <v-btn v-if="token" color="primary" prepend-icon="mdi-download" class="me-2 mb-2" @click="downloadInvoice">Скачать счёт</v-btn>
    </template>

    <v-btn v-if="me" to="/account/" variant="tonal" class="me-2 mb-2">Мои заказы</v-btn>
    <v-btn to="/catalog/" variant="text" class="mb-2">Продолжить покупки</v-btn>
  </v-card>
</template>
