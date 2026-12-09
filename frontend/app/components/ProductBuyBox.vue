<script setup lang="ts">
import type { components } from '~/types/api'
import { fieldErrors } from '~/utils/authForm'
import { stepQuantity } from '~/utils/cart'
import { formatPrice } from '~/utils/format'

const props = defineProps<{
  item: components['schemas']['CartItemReference']
  price: number | null
  priceRequest: string
}>()

const { cart, add, setQuantity, remove } = useCart()
const pending = ref(false)
const message = ref('')
const askPrice = ref(false)
const line = computed(() => cart.value?.items.find(row =>
  row.product_slug === props.item.product && row.applicability_id === props.item.applicability,
))
const priced = computed(() => (props.price ?? 0) > 0)

async function run(action: () => Promise<unknown>) {
  if (pending.value) return
  pending.value = true
  message.value = ''
  try {
    await action()
  } catch (error) {
    const errors = fieldErrors((error as { data?: unknown } | null)?.data)
    message.value = errors.product ?? errors.applicability ?? errors.quantity ?? errors.form
      ?? 'Корзина не ответила. Попробуйте ещё раз.'
  } finally {
    pending.value = false
  }
}

function addItem() {
  run(() => add(props.item.product, props.item.applicability))
}

function step(delta: 1 | -1) {
  const row = line.value
  if (!row) return
  const next = stepQuantity(row.quantity, delta)
  run(() => next ? setQuantity(row.id, next) : remove(row.id))
}
</script>

<template>
  <div class="buy-box">
    <template v-if="!priced">
      <v-btn class="buy-bar" color="primary" variant="tonal" block aria-label="Узнать цену" @click="askPrice = true">
        <span>Узнать цену</span>
        <span class="buy-bar-price">по запросу</span>
      </v-btn>
      <v-dialog v-model="askPrice" max-width="640" aria-label="Узнать цену">
        <InquiryForm kind="feedback" title="Узнать цену" :message="priceRequest" class="mt-0" />
      </v-dialog>
    </template>

    <div v-else-if="line" class="buy-in-cart">
      <div class="buy-stepper" role="group" aria-label="Количество в корзине">
        <button
          type="button"
          class="buy-stepper-btn"
          :aria-label="line.quantity === 1 ? 'Убрать из корзины' : 'Уменьшить количество'"
          :disabled="pending"
          @click="step(-1)"
        >
          <v-icon :icon="line.quantity === 1 ? 'mdi-delete-outline' : 'mdi-minus'" size="20" />
        </button>
        <output class="buy-stepper-value" aria-live="polite">{{ line.quantity }}</output>
        <button
          type="button"
          class="buy-stepper-btn"
          aria-label="Увеличить количество"
          :disabled="pending || line.quantity >= 99"
          @click="step(1)"
        >
          <v-icon icon="mdi-plus" size="20" />
        </button>
      </div>
      <v-btn to="/cart/" color="primary" variant="flat" block class="buy-bar buy-go">
        <span>Перейти в корзину</span>
        <span class="buy-bar-price">{{ formatPrice(line.line_total) }}</span>
      </v-btn>
    </div>

    <v-btn v-else class="buy-bar" color="primary" variant="flat" block :loading="pending" @click="addItem">
      <span>В корзину</span>
      <span class="buy-bar-price">{{ formatPrice(price) }}</span>
    </v-btn>

    <p v-if="message" role="alert" class="buy-error">{{ message }}</p>
  </div>
</template>

<style scoped>
.buy-bar {
  height: 56px !important;
  border-radius: 12px;
  letter-spacing: normal;
  text-transform: none;
}

.buy-bar :deep(.v-btn__content) {
  display: flex;
  justify-content: space-between;
  width: 100%;
  gap: 16px;
  font-size: 1rem;
  font-weight: 700;
}

.buy-bar :deep(.v-btn__content) > span:first-child {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Цена — главная цифра на странице: справа в кнопке, отделена пунктиром «линии реза». */
.buy-bar-price {
  padding-left: 16px;
  border-left: 1px dashed currentcolor;
  font-size: 1.375rem;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.buy-in-cart {
  display: flex;
  gap: 10px;
}

.buy-stepper {
  display: flex;
  flex: none;
  align-items: center;
  height: 56px;
  border: 1px solid rgb(var(--v-theme-primary));
  border-radius: 12px;
}

.buy-stepper-btn {
  display: grid;
  width: 44px;
  height: 100%;
  place-items: center;
  border: 0;
  background: none;
  color: rgb(var(--v-theme-primary-darken));
  cursor: pointer;
}

.buy-stepper-btn:disabled {
  opacity: 0.4;
  cursor: default;
}

.buy-stepper-btn:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary-darken));
  outline-offset: -4px;
  border-radius: 10px;
}

.buy-stepper-value {
  min-width: 2ch;
  font-size: 1.125rem;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  text-align: center;
}

.buy-go {
  flex: 1;
  min-width: 0;
}

/* На телефоне рядом со счётчиком сумма не помещается: остаётся «Перейти в корзину». */
@media (max-width: 479px) {
  .buy-go .buy-bar-price {
    display: none;
  }

  .buy-go :deep(.v-btn__content) {
    justify-content: center;
  }
}

.buy-error {
  margin-top: 8px;
  color: rgb(var(--v-theme-error));
  font-size: 0.8125rem;
}
</style>
