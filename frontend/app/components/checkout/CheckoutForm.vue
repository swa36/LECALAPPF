<script setup lang="ts">
import type { components } from '~/types/api'
import { apiResponseStatus } from '~/utils/apiError'
import { formatCartPrice } from '~/utils/cart'
import { csrfHeader } from '~/utils/csrf'
import { orderSnapshot, pushEcommerce } from '~/utils/ecommerce'
import { completeOrder, type OrderResult } from '~/utils/orderCompletion'
import { checkInn, INN_KIND_LABEL, innDigits } from '~/utils/inn'
import {
  checkoutEmailCandidate, checkoutErrors, checkoutErrorStep, idempotencyKeys, phoneDigits,
  validateCheckout, validateContacts, validateDelivery, validatePayment,
  type CheckoutDelivery, type CheckoutEmailStatus, type CheckoutFields, type CheckoutStep,
} from '~/utils/checkout'

type Schemas = components['schemas']
type PaymentMethod = 'card' | 'invoice'

const props = defineProps<{ goodsTotal: number }>()

const api = useStorefrontApi()
const { me, refresh: refreshMe } = useAuth()
const { cart } = useCart()
const payment = useOrderPayment()
const reportPayment = usePaymentGoal()
const reportOrder = useOrderCreatedGoal()
const paymentToken = useCheckoutPaymentToken()
const accountCreated = useCheckoutAccountCreated()
const oldPrices = useCartOldPrices()

const options = ref<Schemas['DeliveryOptions'] | null>(null)
const publicId = ref<string | null>(null)
const optionsFailed = ref(false)

const recipient = reactive({ last_name: '', first_name: '', email: '', phone: '', inn: '', organization: '' })
const comment = ref('')
const showComment = ref(false)
const personalDataConsent = ref(false)
const receiptConsent = ref(false)
const delivery = ref<CheckoutDelivery | null>(null)
const deliverySummary = ref('')
const estimate = ref<Schemas['Tariff'] | null | undefined>()
const paymentMethod = ref<PaymentMethod>('invoice')
const errors = ref<Record<string, string>>({})
const pending = ref(false)
const notice = ref('')
const loginOpen = ref(false)
const signedInToast = ref(false)
const innTouched = ref(false)
// Форма рисуется только в браузере (<ClientOnly>), поэтому crypto.randomUUID доступен.
const orderKeys = idempotencyKeys()

useHead({
  link: [{ rel: 'preconnect', href: 'https://widget.cloudpayments.ru', crossorigin: '' }],
})

/** Открытый шаг и самый дальний, до которого покупатель уже дошёл. */
const step = ref<CheckoutStep>(1)
const reached = ref<CheckoutStep>(1)

// Пока покупатель на шаге оплаты, заранее подгружаем скрипт CloudPayments и CSRF-cookie.
watch([step, paymentMethod, publicId], ([currentStep, method, id]) => {
  if (currentStep === 3 && method === 'card' && id) payment.preload()
  if (currentStep === 3 && !csrfHeader(document.cookie)['X-CSRFToken']) {
    void api.get<void>('/api/v1/account/csrf/').catch(() => undefined)
  }
}, { immediate: true })

function fillFromProfile(user: NonNullable<typeof me.value>) {
  recipient.email = user.email
  recipient.last_name ||= user.last_name
  recipient.first_name ||= user.first_name
  recipient.phone ||= user.phone
  recipient.inn ||= user.inn ?? ''
  recipient.organization ||= user.organization ?? ''
}

watch(me, (user) => {
  if (!user) return
  fillFromProfile(user)
  // Покупателю с заполненным профилем контакты вводить не нужно — сразу к получению.
  if (step.value === 1 && !Object.keys(validateContacts(recipient)).length) goTo(2)
}, { immediate: true })

// Как в jootoon: гостю с e-mail существующего аккаунта предлагаем войти, заказ без входа не оформляем.
const emailStatus = ref<CheckoutEmailStatus>('idle')
const canRegister = ref(true)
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
      const status = await api.request<Schemas['CheckoutEmailStatus']>(
        '/api/v1/account/checkout-email-status/', { method: 'POST', body: { email } },
      )
      if (request !== emailRequest) return
      emailStatus.value = status.registered ? 'registered' : 'available'
      canRegister.value = status.can_register
    } catch {
      // Проверка не ответила — заказ не держим: сервер всё равно не пропустит занятый адрес.
      if (request === emailRequest) emailStatus.value = 'error'
    }
  }, 450)
})

const emailHint = computed(() => {
  if (me.value) return ''
  if (emailStatus.value === 'checking') return 'Проверяем адрес…'
  if (emailStatus.value !== 'available') return ''
  return canRegister.value
    ? 'Создадим личный кабинет и пришлём пароль на эту почту.'
    : 'С этой почтой заказ оформим без личного кабинета: по 406-ФЗ кабинет открывается только с почтой в зоне .ru или .рф.'
})

onMounted(async () => {
  try {
    const [deliveryOptions, payments] = await Promise.all([
      api.get<Schemas['DeliveryOptions']>('/api/v1/delivery/options/'),
      api.get<Schemas['PaymentOptions']>('/api/v1/payments/cloudpayments/options/'),
    ])
    options.value = deliveryOptions
    publicId.value = payments.public_id
    if (publicId.value) paymentMethod.value = 'card'
  } catch {
    optionsFailed.value = true
  }
})

// Согласие на обработку данных даётся один раз: у вошедшего покупателя оно уже в профиле (по действующей политике).
const consentGiven = computed(() => !!me.value?.personal_data_consent)

const deliveryEnabled = computed(() => options.value?.delivery_enabled ?? false)
const pickup = computed(() => options.value?.pickup ?? null)

const contactsValid = computed(() => !Object.keys(validateContacts(recipient)).length && !emailBlocked.value)
const deliveryValid = computed(() => !Object.keys(validateDelivery(delivery.value)).length)

function stepValid(number: CheckoutStep) {
  return number === 1 ? contactsValid.value : number === 2 ? deliveryValid.value : false
}

function stepState(number: CheckoutStep): 'open' | 'done' | 'locked' {
  if (number === step.value) return 'open'
  return number <= reached.value && stepValid(number) ? 'done' : 'locked'
}

function goTo(number: CheckoutStep) {
  step.value = number
  if (number > reached.value) reached.value = number
}

async function focusFirstError() {
  await nextTick()
  document.querySelector<HTMLElement>('.checkout .v-input--error input, .checkout .v-input--error textarea, .checkout [role="alert"]')
    ?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  document.querySelector<HTMLElement>('.checkout .v-input--error input, .checkout .v-input--error textarea')?.focus({ preventScroll: true })
}

async function scrollToStep(number: CheckoutStep) {
  await nextTick()
  document.getElementById(`checkout-step-${number}`)?.scrollIntoView({ block: 'start', behavior: 'smooth' })
}

/** «Дальше»: проверяем шаг и открываем следующий незавершённый. */
function next(from: CheckoutStep) {
  errors.value = from === 1 ? validateContacts(recipient) : validateDelivery(delivery.value)
  if (Object.keys(errors.value).length) return focusFirstError()
  if (from === 1 && emailBlocked.value) return
  let target = (from + 1) as CheckoutStep
  while (target < 3 && target < reached.value && stepValid(target)) target = (target + 1) as CheckoutStep
  goTo(target)
  return scrollToStep(target)
}

function edit(number: CheckoutStep) {
  errors.value = {}
  step.value = number
  return scrollToStep(number)
}

async function signedIn() {
  const user = await refreshMe().catch(() => null)
  if (user) fillFromProfile(user)
  emailStatus.value = 'idle'
  signedInToast.value = true
  if (step.value === 1 && contactsValid.value) {
    goTo(deliveryValid.value && reached.value >= 3 ? 3 : 2)
    await scrollToStep(step.value)
  }
}

const contactsSummary = computed(() => [
  [recipient.first_name.trim(), recipient.last_name.trim()].filter(Boolean).join(' '),
  recipient.email.trim(),
  recipient.phone.trim(),
].filter(Boolean).join(', '))

const innCheck = computed(() => checkInn(recipient.inn))
const innError = computed(() => errors.value.inn || (innTouched.value && !innCheck.value.ok ? innCheck.value.error : ''))
const innHint = computed(() => innCheck.value.ok ? `✓ ${INN_KIND_LABEL[innCheck.value.kind]}` : '10 цифр у организации, 12 у ИП')
const entrepreneur = computed(() => recipient.inn.length === 12)

function setInn(value: string | null) {
  recipient.inn = innDigits(value ?? '')
  if (errors.value.inn) errors.value = { ...errors.value, inn: '' }
}

function choosePayment(method: PaymentMethod) {
  paymentMethod.value = method
  errors.value = {}
}

// К оплате — только товары; доставку покупатель платит при получении, на сайте — примерная стоимость.
const deliveryNote = computed(() => {
  const chosen = delivery.value
  if (!chosen) return 'Доставка оплачивается при получении'
  if (chosen.method === 'pickup') return 'Самовывоз, бесплатно'
  if (estimate.value === undefined) return 'Доставку рассчитываем…'
  if (!estimate.value) return 'Доставку рассчитает менеджер'
  return `Доставка ≈ ${formatCartPrice(estimate.value.price)} при получении`
})

const ctaText = computed(() => {
  if (pending.value) return 'Оформляем…'
  return paymentMethod.value === 'card' ? 'Оплатить' : 'Получить счёт'
})

function fields(): CheckoutFields {
  return {
    ...recipient,
    personal_data_consent: personalDataConsent.value || consentGiven.value,
    receipt_consent: receiptConsent.value,
    payment_method: paymentMethod.value,
    delivery: delivery.value ?? { method: 'point' },
  }
}

function requestBody(): Schemas['CreateSiteOrder'] {
  const invoice = paymentMethod.value === 'invoice'
  const chosen = delivery.value!
  return {
    last_name: recipient.last_name.trim(),
    first_name: recipient.first_name.trim(),
    email: recipient.email.trim(),
    phone: phoneDigits(recipient.phone),
    inn: invoice ? recipient.inn.trim() : (recipient.inn.trim() || null),
    organization: invoice ? recipient.organization.trim() : (recipient.organization.trim() || null),
    comment: comment.value.trim(),
    delivery: {
      ...chosen,
      country: chosen.country ?? 'RU',
      address: chosen.address?.trim() || undefined,
      point_address: chosen.point_address?.trim() || undefined,
    },
    payment_method: paymentMethod.value,
    expected_total: props.goodsTotal,
    receipt_consent: receiptConsent.value,
    personal_data_consent: personalDataConsent.value,
    idempotency_key: orderKeys.current,
  }
}

// Токен оплаты — секрет: на страницу результата он идёт через состояние, не через адрес (адрес видит Метрика).
function showResult(order: Schemas['SiteOrderCreated'], status: OrderResult) {
  paymentToken.value = order.payment_token
  return navigateTo({ path: '/checkout/result/', query: { status, number: order.number } })
}

async function payByCard(order: Schemas['SiteOrderCreated'], total: number) {
  const result = await payment.pay(`/api/v1/pay/${order.payment_token}/payment-data/`)
  if (result === 'success') reportPayment(order.number, total)
  return result
}

/** Ошибку показываем на её шаге: свёрнутый шаг раскрывается. */
async function showErrors(found: Record<string, string>) {
  errors.value = found
  const target = checkoutErrorStep(found)
  if (target && target !== step.value) step.value = target
  if (found.inn) innTouched.value = true
  // Политику обновили, пока страница была открыта: профиль скажет, что согласие нужно снова.
  if (found.personal_data_consent && consentGiven.value) await refreshMe().catch(() => null)
  await focusFirstError()
}

function rememberOldPrices(fresh: Schemas['OrderPricesChanged']['cart']) {
  const before = new Map((cart.value?.items ?? []).map(item => [item.id, item.unit_price]))
  oldPrices.value = Object.fromEntries(fresh.items
    .filter(item => before.has(item.id) && before.get(item.id) !== item.unit_price)
    .map(item => [item.id, before.get(item.id)!]))
}

async function submit() {
  if (pending.value || step.value !== 3) return
  notice.value = ''
  if (emailBlocked.value) {
    step.value = 1
    return focusFirstError()
  }
  const found = validateCheckout(fields())
  if (Object.keys(found).length) return showErrors(found)

  pending.value = true
  const ordered = orderSnapshot(cart.value?.items ?? [], props.goodsTotal)
  try {
    if (!csrfHeader(document.cookie)['X-CSRFToken']) {
      await api.get<void>('/api/v1/account/csrf/')
    }
    const order = await api.request<Schemas['SiteOrderCreated']>('/api/v1/orders/', { method: 'POST', body: requestBody() })
    orderKeys.rotate()
    // Покупка уходит здесь, а не на странице результата: её обновление не должно задвоить событие.
    pushEcommerce('purchase', ordered.products, { id: order.number, revenue: ordered.total })
    reportOrder(order.number, ordered.total)
    oldPrices.value = {}
    await completeOrder(order.payment_method, {
      pay: () => payByCard(order, ordered.total),
      // Гостя с новым e-mail сервер регистрирует и сразу авторизует: перечитываем профиль для шапки.
      refreshProfile: async () => {
        if (!me.value) accountCreated.value = !!(await refreshMe())
      },
      showResult: async status => showResult(order, status),
    })
  } catch (error) {
    const status = apiResponseStatus(error)
    const data = (error as { data?: unknown } | null)?.data
    if (status === 409 && (data as Schemas['OrderConflict'] | undefined)?.code === 'email_already_registered') {
      emailStatus.value = 'registered'
      step.value = 1
      loginOpen.value = true
    } else if (status === 409 && (data as Schemas['OrderPricesChanged'] | undefined)?.code === 'prices_changed') {
      const fresh = (data as Schemas['OrderPricesChanged']).cart
      rememberOldPrices(fresh)
      cart.value = fresh
      notice.value = 'Цены изменились: проверьте корзину выше и оформите заказ ещё раз.'
      document.getElementById('cart-title')?.scrollIntoView({ behavior: 'smooth' })
    } else if (status === 400) {
      const found = checkoutErrors(data)
      await showErrors(Object.keys(found).length ? found : { form: 'Проверьте данные заказа.' })
    } else if (status === 503) {
      errors.value = { form: (data as { detail?: string } | undefined)?.detail || 'Доставка временно недоступна. Выберите самовывоз или попробуйте позже.' }
    } else {
      errors.value = { form: 'Не удалось оформить заказ. Попробуйте ещё раз.' }
    }
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <form class="checkout ym-hide-content" method="post" novalidate @submit.prevent="submit">
    <h2 class="checkout-heading">Оформление заказа</h2>
    <v-defaults-provider :defaults="{ VTextField: { variant: 'outlined', density: 'comfortable' }, VTextarea: { variant: 'outlined', density: 'comfortable' }, VAutocomplete: { variant: 'outlined', density: 'comfortable' }, VCombobox: { variant: 'outlined', density: 'comfortable' } }">
      <ol class="checkout-steps">
        <CheckoutStep
          id="checkout-step-1" :number="1" title="Контакты" :state="stepState(1)" :summary="contactsSummary"
          preview="Почта, телефон и имя получателя" @edit="edit(1)"
        >
          <template v-if="!me" #action>
            <span class="step-login">Уже покупали? <button type="button" class="link-button" @click="loginOpen = true">Войти</button></span>
          </template>
          <div class="fields-grid">
            <v-text-field
              v-model.trim="recipient.email" label="E-mail" name="email" type="email" autocomplete="email" maxlength="254"
              :error="emailStatus === 'registered' && !me" :error-messages="errors.email"
              :hint="emailHint" persistent-hint
              :class="{ 'field-warning': emailStatus === 'registered' && !me }"
            />
            <PhoneField v-model="recipient.phone" :error-messages="errors.phone" />
          </div>
          <div v-if="!me && emailStatus === 'registered'" class="registered" role="alert">
            <v-icon icon="mdi-account-alert-outline" size="22" />
            <div>
              <p><b>Эта почта уже зарегистрирована.</b> Войдите — оформление продолжится с этой корзиной.</p>
              <div class="registered-actions">
                <v-btn color="primary" variant="flat" @click="loginOpen = true">Войти</v-btn>
                <button type="button" class="link-button" @click="recipient.email = ''">или укажите другую почту</button>
              </div>
            </div>
          </div>
          <div class="fields-grid">
            <v-text-field v-model="recipient.first_name" label="Имя" name="first_name" autocomplete="given-name" maxlength="150" :error-messages="errors.first_name" />
            <v-text-field v-model="recipient.last_name" label="Фамилия" name="last_name" autocomplete="family-name" maxlength="150" :error-messages="errors.last_name" />
          </div>
          <v-btn color="primary" size="large" class="step-next" :disabled="emailBlocked" @click="next(1)">Дальше: получение</v-btn>
        </CheckoutStep>

        <CheckoutStep
          id="checkout-step-2" :number="2" title="Получение" :state="stepState(2)" :summary="deliverySummary"
          preview="Город, способ доставки и пункт выдачи" @edit="edit(2)"
        >
          <v-progress-linear v-if="!options && !optionsFailed" indeterminate color="primary" />
          <v-alert v-else-if="optionsFailed" type="error" variant="tonal" role="alert">
            Не удалось загрузить способы получения. Обновите страницу.
          </v-alert>
          <p v-else-if="!deliveryEnabled && !pickup" class="text-muted">Доставка временно недоступна. Свяжитесь с нами, и мы подскажем, как получить заказ.</p>
          <template v-else>
            <CheckoutDeliveryPicker
              v-model="delivery"
              v-model:estimate="estimate"
              v-model:summary="deliverySummary"
              :carriers="options!.carriers"
              :maps-key="options!.maps_key"
              :delivery-enabled="deliveryEnabled"
              :pickup="pickup"
              :errors="errors"
            />
            <p class="delivery-pay-note text-muted">Доставку оплачиваете при получении, на сайте — примерная стоимость.</p>
            <v-btn color="primary" size="large" class="step-next" :disabled="!delivery" @click="next(2)">Дальше: оплата</v-btn>
          </template>
        </CheckoutStep>

        <CheckoutStep id="checkout-step-3" :number="3" title="Оплата" :state="stepState(3)" preview="Картой онлайн или счёт для организации" last>
          <div class="pay-tiles" role="radiogroup" aria-label="Способ оплаты">
            <button v-if="publicId" type="button" role="radio" class="pay-tile" :aria-checked="paymentMethod === 'card'" @click="choosePayment('card')">
              <v-icon icon="mdi-credit-card-outline" size="26" />
              <span><strong>Картой онлайн</strong><span>Сразу после оформления, чек придёт на почту</span></span>
            </button>
            <button type="button" role="radio" class="pay-tile" :aria-checked="paymentMethod === 'invoice'" @click="choosePayment('invoice')">
              <v-icon icon="mdi-file-document-outline" size="26" />
              <span><strong>Счёт для организации или ИП</strong><span>Пришлём PDF на почту, оплата по реквизитам</span></span>
            </button>
          </div>

          <div v-if="paymentMethod === 'invoice'" class="fields-grid fields-grid--invoice">
            <v-text-field
              :model-value="recipient.inn" label="ИНН" name="inn" inputmode="numeric" autocomplete="off" maxlength="12"
              :error-messages="innError" :hint="innHint" persistent-hint
              :class="{ 'field-success': innCheck.ok }"
              @update:model-value="setInn" @blur="innTouched = recipient.inn.length > 0 || innTouched"
            />
            <v-text-field
              v-model="recipient.organization" :label="entrepreneur ? 'ИП (ФИО полностью)' : 'Название организации'"
              name="organization" autocomplete="organization" maxlength="255"
              :placeholder="entrepreneur ? 'ИП Иванов Иван Иванович' : 'ООО «Ромашка»'"
              :error-messages="errors.organization"
            />
          </div>

          <button v-if="!showComment" type="button" class="link-button comment-toggle" @click="showComment = true">+ Комментарий к заказу</button>
          <v-textarea
            v-else v-model="comment" name="comment" label="Комментарий к заказу" rows="2" auto-grow maxlength="2000"
            class="mt-2" :error-messages="errors.comment" autofocus
          />

          <div class="consents">
            <v-checkbox v-if="!consentGiven" v-model="personalDataConsent" density="compact" hide-details="auto" :error-messages="errors.personal_data_consent">
              <template #label>
                <span>Согласен на обработку персональных данных по <NuxtLink to="/policy/" target="_blank" @click.stop>политике конфиденциальности</NuxtLink></span>
              </template>
            </v-checkbox>
            <v-checkbox
              v-if="paymentMethod === 'card'"
              v-model="receiptConsent"
              density="compact"
              hide-details="auto"
              label="Согласен получить кассовый чек на e-mail"
              :error-messages="errors.receipt_consent"
            />
          </div>
        </CheckoutStep>
      </ol>

      <v-alert v-if="notice" type="warning" variant="tonal" class="mt-4" role="alert">{{ notice }}</v-alert>
      <v-alert v-if="errors.form" type="error" variant="tonal" class="mt-4" role="alert">{{ errors.form }}</v-alert>

      <div class="checkout-bar" aria-live="polite">
        <div class="checkout-bar-inner">
          <div class="checkout-bar-sum">
            <span class="checkout-bar-label">К оплате за товары</span>
            <strong>{{ formatCartPrice(goodsTotal) }}</strong>
            <span class="checkout-bar-note">{{ deliveryNote }}</span>
          </div>
          <v-btn
            type="submit" color="primary" size="x-large" class="checkout-bar-cta"
            :disabled="step !== 3 || pending || !options"
          >
            {{ ctaText }}<span v-if="!pending && paymentMethod === 'card'" class="checkout-bar-cta-sum">&nbsp;{{ formatCartPrice(goodsTotal) }}</span>
          </v-btn>
        </div>
      </div>
    </v-defaults-provider>

    <CheckoutLoginDialog v-model="loginOpen" :email="recipient.email" @signed-in="signedIn" />
    <v-snackbar v-model="signedInToast" color="success" location="top" timeout="5000">
      Вы вошли. Контакты и реквизиты взяли из профиля, корзина сохранилась.
    </v-snackbar>
  </form>
</template>

<style scoped>
.checkout {
  margin-top: 32px;
}

.checkout-heading {
  margin-bottom: 18px;
  font-size: 1.375rem;
  font-weight: 800;
}

.checkout-steps {
  padding: 0;
  list-style: none;
}

.fields-grid {
  display: grid;
  gap: 4px 12px;
}

.step-login {
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}

.link-button {
  color: rgb(var(--v-theme-primary-darken));
  font-weight: 650;
  text-decoration: underline;
  text-decoration-thickness: 1px;
  text-underline-offset: 3px;
}

.link-button:hover {
  text-decoration-thickness: 2px;
}

.registered {
  display: flex;
  gap: 12px;
  margin: 4px 0 16px;
  padding: 14px 16px;
  border-radius: 12px;
  background: rgba(var(--v-theme-warning), 0.12);
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.9375rem;
}

.registered > .v-icon {
  color: rgb(var(--v-theme-warning));
}

.registered-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  margin-top: 10px;
  font-size: 0.875rem;
}

.field-warning :deep(.v-field) {
  --v-theme-error: var(--v-theme-warning);
}

.field-success :deep(.v-messages__message) {
  color: rgb(var(--v-theme-success));
  font-weight: 650;
  opacity: 1;
}

.step-next {
  margin-top: 12px;
  letter-spacing: normal;
}

.delivery-pay-note {
  margin-top: 12px;
  font-size: 0.8125rem;
}

.pay-tiles {
  display: grid;
  gap: 10px;
  margin-bottom: 16px;
}

.pay-tile {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 14px 16px;
  border: 1.5px solid rgb(var(--v-border-color));
  border-radius: 12px;
  text-align: start;
  transition: border-color 0.15s, background-color 0.15s;
}

.pay-tile > span {
  display: grid;
  gap: 2px;
}

.pay-tile > span > span {
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
}

.pay-tile .v-icon {
  color: rgb(var(--v-theme-muted));
}

.pay-tile:hover {
  border-color: rgba(var(--v-theme-primary), 0.5);
}

.pay-tile[aria-checked='true'] {
  border-color: rgb(var(--v-theme-primary));
  background: rgba(var(--v-theme-primary), 0.06);
}

.pay-tile[aria-checked='true'] .v-icon {
  color: rgb(var(--v-theme-primary));
}

.pay-tile:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: 2px;
}

.fields-grid--invoice {
  margin-bottom: 4px;
}

.comment-toggle {
  margin-top: 4px;
  font-size: 0.875rem;
}

.consents {
  margin-top: 12px;
}

/* Итог и кнопка всегда под рукой; полоса согласия, пока видна, поднимает её. */
.checkout-bar {
  position: sticky;
  bottom: var(--pdn-bar-height, 0px);
  z-index: 5;
  margin: 24px -12px 0;
  padding: 0 12px max(12px, env(safe-area-inset-bottom));
  background: linear-gradient(to bottom, transparent, rgb(var(--v-theme-background)) 14px);
}

.checkout-bar-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 14px;
  padding: 14px 16px 14px 20px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
  box-shadow: 0 -4px 24px rgba(var(--v-theme-primary), 0.1);
}

.checkout-bar-sum {
  display: grid;
  min-width: 0;
}

.checkout-bar-label,
.checkout-bar-note {
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
}

.checkout-bar-sum strong {
  font-size: 1.375rem;
  font-weight: 800;
  line-height: 1.2;
}

.checkout-bar-cta {
  flex: none;
  min-width: 220px;
  letter-spacing: normal;
}

@media (min-width: 600px) {
  .fields-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .pay-tiles {
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  }
}

@media (max-width: 599px) {
  .checkout-heading {
    font-size: 1.25rem;
  }

  .step-next {
    width: 100%;
  }

  .checkout-bar-inner {
    gap: 10px;
    padding: 10px 10px 10px 14px;
  }

  .checkout-bar-sum strong {
    font-size: 1.125rem;
  }

  .checkout-bar-label {
    display: none;
  }

  .checkout-bar-cta {
    min-width: 0;
    flex: 0 1 auto;
    padding-inline: 18px;
  }

  .checkout-bar-cta-sum {
    display: none;
  }
}
</style>
