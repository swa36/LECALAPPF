<script setup lang="ts">
import type { components } from '~/types/api'
import { apiResponseStatus } from '~/utils/apiError'
import { formatCartPrice } from '~/utils/cart'
import { pushEcommerce, ymProductFromCartItem } from '~/utils/ecommerce'
import {
  checkoutEmailCandidate, checkoutErrors, deliveryEstimateText, idempotencyKeys, phoneDigits, REGISTERED_EMAIL_MESSAGE,
  validateCheckout, type CheckoutDelivery, type CheckoutEmailStatus, type CheckoutFields,
} from '~/utils/checkout'

type Schemas = components['schemas']

const props = defineProps<{ goodsTotal: number }>()

const api = useStorefrontApi()
const { me, refresh: refreshMe } = useAuth()
const { cart } = useCart()
const payment = useOrderPayment()
const reportPayment = usePaymentGoal()
const paymentToken = useCheckoutPaymentToken()
const accountCreated = useCheckoutAccountCreated()
const loginEmail = useLoginEmail()

const options = ref<Schemas['DeliveryOptions'] | null>(null)
const publicId = ref<string | null>(null)
const optionsFailed = ref(false)

const recipient = reactive({ last_name: '', first_name: '', email: '', phone: '', inn: '', organization: '' })
const comment = ref('')
const personalDataConsent = ref(false)
const receiptConsent = ref(false)
const selfPickup = ref(false)
const carrierDelivery = ref<CheckoutDelivery>({ method: 'point' })
const estimate = ref<Schemas['Tariff'] | null | undefined>()
const errors = ref<Record<string, string>>({})
const pending = ref<'card' | 'invoice' | null>(null)
const notice = ref('')
// Форма рисуется только в браузере (<ClientOnly>), поэтому crypto.randomUUID доступен.
const orderKeys = idempotencyKeys()

watch(me, (user) => {
  if (!user) return
  recipient.last_name ||= user.last_name
  recipient.first_name ||= user.first_name
  recipient.email ||= user.email
  recipient.phone ||= user.phone
  recipient.inn ||= user.inn ?? ''
  recipient.organization ||= user.organization ?? ''
}, { immediate: true })

// Как в jootoon: гостю с e-mail существующего аккаунта сразу предлагаем войти, заказ без входа не оформляем.
const emailStatus = ref<CheckoutEmailStatus>('idle')
const emailBlocked = computed(() => !me.value && (emailStatus.value === 'checking' || emailStatus.value === 'registered'))
let emailTimer: ReturnType<typeof setTimeout> | undefined
let emailRequest = 0
onBeforeUnmount(() => clearTimeout(emailTimer))

watch([() => recipient.email, me], ([value, user]) => {
  clearTimeout(emailTimer)
  const request = ++emailRequest
  const email = checkoutEmailCandidate(value)
  if (user || !email) {
    emailStatus.value = 'idle'
    return
  }
  emailStatus.value = 'checking'
  emailTimer = setTimeout(async () => {
    try {
      await api.get<void>('/api/v1/account/csrf/')
      const { registered } = await api.request<Schemas['CheckoutEmailStatus']>(
        '/api/v1/account/checkout-email-status/', { method: 'POST', body: { email } },
      )
      if (request === emailRequest) emailStatus.value = registered ? 'registered' : 'available'
    } catch {
      // Проверка не ответила — заказ не держим: сервер всё равно не пропустит занятый адрес.
      if (request === emailRequest) emailStatus.value = 'error'
    }
  }, 450)
})

function goToLogin() {
  loginEmail.value = recipient.email.trim()
  return navigateTo({ path: '/login/', query: { next: '/cart/' } })
}

onMounted(async () => {
  try {
    const [delivery, payments] = await Promise.all([
      api.get<Schemas['DeliveryOptions']>('/api/v1/delivery/options/'),
      api.get<Schemas['PaymentOptions']>('/api/v1/payments/cloudpayments/options/'),
    ])
    options.value = delivery
    publicId.value = payments.public_id
  } catch {
    optionsFailed.value = true
  }
})

const deliveryEnabled = computed(() => options.value?.delivery_enabled ?? false)
const pickup = computed(() => options.value?.pickup ?? null)
const pickingUp = computed(() => !!pickup.value && (!deliveryEnabled.value || selfPickup.value))
const delivery = computed<CheckoutDelivery>(() => pickingUp.value ? { method: 'pickup' } : carrierDelivery.value)
// К оплате — только товары; доставку покупатель платит при получении, на сайте — примерная стоимость.
const deliveryText = computed(() => {
  const { method, city, provider } = delivery.value
  if (method === 'pickup') return deliveryEstimateText(method, null)
  if (!city) return 'Выберите город'
  if (estimate.value === undefined) return 'Рассчитываем…'
  const carrier = options.value?.carriers.find(item => item.key === provider)?.name
  return [carrier, deliveryEstimateText(method, estimate.value?.price ?? null)].filter(Boolean).join(': ')
})

function fields(paymentMethod: 'card' | 'invoice'): CheckoutFields {
  return {
    ...recipient,
    personal_data_consent: personalDataConsent.value,
    receipt_consent: receiptConsent.value,
    payment_method: paymentMethod,
    delivery: delivery.value,
  }
}

function requestBody(paymentMethod: 'card' | 'invoice'): Schemas['CreateSiteOrder'] {
  const invoice = paymentMethod === 'invoice'
  return {
    last_name: recipient.last_name.trim(),
    first_name: recipient.first_name.trim(),
    email: recipient.email.trim(),
    phone: phoneDigits(recipient.phone),
    inn: invoice ? recipient.inn.trim() : (recipient.inn.trim() || null),
    organization: invoice ? recipient.organization.trim() : (recipient.organization.trim() || null),
    comment: comment.value.trim(),
    delivery: {
      ...delivery.value,
      country: delivery.value.country ?? 'RU',
      address: delivery.value.address?.trim() || undefined,
      point_address: delivery.value.point_address?.trim() || undefined,
    },
    payment_method: paymentMethod,
    expected_total: props.goodsTotal,
    receipt_consent: receiptConsent.value,
    personal_data_consent: personalDataConsent.value,
    idempotency_key: orderKeys.current,
  }
}

// Токен оплаты — секрет: на страницу результата он идёт через состояние, не через адрес (адрес видит Метрика).
function showResult(order: Schemas['SiteOrderCreated'], status: 'paid' | 'fail' | 'invoice') {
  paymentToken.value = order.payment_token
  return navigateTo({ path: '/checkout/result/', query: { status, number: order.number } })
}

async function payByCard(order: Schemas['SiteOrderCreated']) {
  const result = await payment.pay(`/api/v1/pay/${order.payment_token}/payment-data/`)
  if (result === 'success') reportPayment(order.number, props.goodsTotal)
  await showResult(order, result === 'success' ? 'paid' : 'fail')
}

async function submit(paymentMethod: 'card' | 'invoice') {
  if (pending.value || emailBlocked.value) return
  notice.value = ''
  errors.value = validateCheckout(fields(paymentMethod))
  if (Object.keys(errors.value).length) {
    await nextTick()
    document.querySelector<HTMLElement>('.checkout .v-input--error input, .checkout .v-input--error textarea')?.focus()
    return
  }

  pending.value = paymentMethod
  try {
    await api.get<void>('/api/v1/account/csrf/')
    const order = await api.request<Schemas['SiteOrderCreated']>('/api/v1/orders/', { method: 'POST', body: requestBody(paymentMethod) })
    orderKeys.rotate()
    // Гостя с новым e-mail сервер регистрирует и сразу авторизует: перечитываем профиль для шапки.
    if (!me.value) accountCreated.value = !!(await refreshMe().catch(() => null))
    // Покупка уходит здесь, а не на странице результата: её обновление не должно задвоить событие.
    pushEcommerce('purchase', (cart.value?.items ?? []).map(i => ymProductFromCartItem(i)), { id: order.number, revenue: props.goodsTotal })
    if (order.payment_method === 'card') {
      await payByCard(order)
    } else {
      await showResult(order, 'invoice')
    }
  } catch (error) {
    const status = apiResponseStatus(error)
    const data = (error as { data?: unknown } | null)?.data
    if (status === 409 && (data as Schemas['OrderConflict'] | undefined)?.code === 'email_already_registered') {
      emailStatus.value = 'registered'
    } else if (status === 409 && (data as Schemas['OrderPricesChanged'] | undefined)?.code === 'prices_changed') {
      cart.value = (data as Schemas['OrderPricesChanged']).cart
      notice.value = 'Цены изменились, проверьте заказ.'
    } else if (status === 400) {
      errors.value = checkoutErrors(data)
      if (!Object.keys(errors.value).length) errors.value = { form: 'Проверьте данные заказа.' }
    } else if (status === 503) {
      errors.value = { form: (data as { detail?: string } | undefined)?.detail || 'Доставка временно недоступна. Выберите самовывоз или попробуйте позже.' }
    } else {
      errors.value = { form: 'Не удалось оформить заказ. Попробуйте ещё раз.' }
    }
  } finally {
    pending.value = null
  }
}
</script>

<template>
  <form class="checkout ym-hide-content" method="post" novalidate @submit.prevent="submit(publicId ? 'card' : 'invoice')">
    <v-defaults-provider :defaults="{ VTextField: { variant: 'outlined', density: 'comfortable' }, VTextarea: { variant: 'outlined', density: 'comfortable' }, VAutocomplete: { variant: 'outlined', density: 'comfortable' }, VCombobox: { variant: 'outlined', density: 'comfortable' }, VSelect: { variant: 'outlined', density: 'comfortable' } }">
      <section class="checkout-block" aria-labelledby="recipient-title">
        <h2 id="recipient-title" class="checkout-title">Получатель</h2>
        <v-row dense>
          <v-col cols="12" sm="6">
            <v-text-field
              v-model="recipient.email" label="E-mail" name="email" type="email" autocomplete="email" maxlength="254"
              :error="emailStatus === 'registered'" :error-messages="errors.email"
              :hint="emailStatus === 'checking' ? 'Проверяем адрес…' : undefined" :persistent-hint="emailStatus === 'checking'"
            />
          </v-col>
          <v-col cols="12" sm="6">
            <PhoneField v-model="recipient.phone" :error-messages="errors.phone" />
          </v-col>
          <v-col v-if="!me && emailStatus === 'registered'" cols="12">
            <v-alert type="warning" variant="tonal" role="alert" class="mb-2">
              <p class="mb-3">{{ REGISTERED_EMAIL_MESSAGE }}</p>
              <v-btn color="primary" variant="flat" @click="goToLogin">Войти в аккаунт</v-btn>
            </v-alert>
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field v-model="recipient.first_name" label="Имя" name="first_name" autocomplete="given-name" maxlength="150" :error-messages="errors.first_name" />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field v-model="recipient.last_name" label="Фамилия" name="last_name" autocomplete="family-name" maxlength="150" :error-messages="errors.last_name" />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field v-model="recipient.organization" label="Организация" name="organization" autocomplete="organization" maxlength="255" hint="Нужна для счёта" persistent-hint :error-messages="errors.organization" />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field v-model="recipient.inn" label="ИНН" name="inn" inputmode="numeric" maxlength="12" hint="Нужен для счёта" persistent-hint :error-messages="errors.inn" />
          </v-col>
        </v-row>
      </section>

      <section class="checkout-block" aria-labelledby="delivery-title">
        <h2 id="delivery-title" class="checkout-title">Способ получения</h2>
        <v-progress-linear v-if="!options && !optionsFailed" indeterminate color="primary" />
        <v-alert v-else-if="optionsFailed" type="error" variant="tonal" role="alert">
          Не удалось загрузить способы получения. Обновите страницу.
        </v-alert>
        <template v-else>
          <CheckoutDeliveryPicker
            v-if="deliveryEnabled"
            v-show="!pickingUp"
            v-model="carrierDelivery"
            v-model:estimate="estimate"
            :carriers="options!.carriers"
            :maps-key="options!.maps_key"
            :errors="errors"
          />
          <v-checkbox
            v-if="deliveryEnabled && pickup"
            v-model="selfPickup"
            label="Забрать заказ самостоятельно"
            hide-details
            density="compact"
          />
          <p v-if="pickingUp && pickup">Забрать заказ: {{ pickup.address }}</p>
          <p v-else-if="!deliveryEnabled" class="text-muted">Доставка временно недоступна. Свяжитесь с нами, и мы подскажем, как получить заказ.</p>
        </template>
      </section>

      <section class="checkout-block" aria-labelledby="comment-title">
        <h2 id="comment-title" class="checkout-title">Комментарий к заказу</h2>
        <v-textarea v-model="comment" name="comment" label="Комментарий" rows="3" auto-grow maxlength="2000" :error-messages="errors.comment" />
      </section>

      <section class="checkout-block">
        <v-checkbox v-model="personalDataConsent" density="compact" hide-details="auto" :error-messages="errors.personal_data_consent">
          <template #label>
            <span>Согласен на обработку персональных данных по <NuxtLink to="/policy/" target="_blank" @click.stop>политике конфиденциальности</NuxtLink></span>
          </template>
        </v-checkbox>
        <v-checkbox
          v-if="publicId"
          v-model="receiptConsent"
          density="compact"
          hide-details="auto"
          label="Согласен получить кассовый чек на e-mail (нужно для оплаты картой)"
          :error-messages="errors.receipt_consent"
        />
      </section>

      <div class="checkout-total" aria-live="polite">
        <p><span>Товары</span><span>{{ formatCartPrice(goodsTotal) }}</span></p>
        <p><span>Доставка</span><span>{{ deliveryText }}</span></p>
        <p class="checkout-sum"><span>К оплате</span><strong>{{ formatCartPrice(goodsTotal) }}</strong></p>
      </div>

      <v-alert v-if="notice" type="warning" variant="tonal" class="mb-4" role="alert">{{ notice }}</v-alert>
      <v-alert v-if="errors.form" type="error" variant="tonal" class="mb-4" role="alert">{{ errors.form }}</v-alert>

      <div class="checkout-actions">
        <v-btn
          v-if="publicId"
          color="primary"
          size="large"
          :loading="pending === 'card'"
          :disabled="pending !== null || !options || emailBlocked"
          @click="submit('card')"
        >
          Оплатить онлайн
        </v-btn>
        <v-btn
          :color="publicId ? undefined : 'primary'"
          :variant="publicId ? 'outlined' : 'flat'"
          size="large"
          :loading="pending === 'invoice'"
          :disabled="pending !== null || !options || emailBlocked"
          @click="submit('invoice')"
        >
          Получить счёт
        </v-btn>
      </div>
    </v-defaults-provider>
  </form>
</template>

<style scoped>
.checkout {
  display: grid;
  gap: 16px;
  margin-top: 32px;
}

.checkout-block {
  padding: 16px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
  background: rgb(var(--v-theme-surface));
}

.checkout-title {
  margin-bottom: 12px;
  font-size: 1.125rem;
  font-weight: 750;
}

.checkout-total {
  display: grid;
  gap: 4px;
  padding: 14px 16px;
  border-radius: 12px;
  background: rgb(var(--v-theme-surface));
}

.checkout-total p {
  display: flex;
  justify-content: space-between;
  gap: 16px;
}

.checkout-sum strong {
  font-size: 1.25rem;
}

.checkout-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 12px;
}

/* Подсказка «Нужна для счёта» не должна прилипать к следующему полю. */
.checkout :deep(.v-input--has-hint) {
  margin-bottom: 12px;
}

@media (max-width: 599px) {
  .checkout-actions > .v-btn {
    flex: 1 1 100%;
  }
}
</style>
