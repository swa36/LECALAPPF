<script setup lang="ts">
import type { components } from '~/types/api'
import { apiResponseStatus } from '~/utils/apiError'
import { clampQuantity, formatCartPrice } from '~/utils/cart'

type CartItem = components['schemas']['CartItem']

useSeoMeta({ title: 'Корзина', robots: 'noindex, follow' })
if (import.meta.server) useResponseHeader('Cache-Control').value = 'private, no-store'

const app = useNuxtApp()
const variants = useImageVariants()
const { cart, load, loadSession, remove, setQuantity } = useCart()
const oldPrices = useCartOldPrices()
const pending = ref(false)
const message = ref('')

async function reload() {
  if (pending.value) return
  pending.value = true
  message.value = ''
  try {
    await load()
  } catch {
    message.value = 'Не удалось загрузить корзину. Попробуйте ещё раз.'
  } finally {
    pending.value = false
  }
}

async function changeCart(action: () => Promise<unknown>) {
  if (pending.value) return
  pending.value = true
  message.value = ''
  oldPrices.value = {}
  try {
    await action()
  } catch (error) {
    message.value = 'Не удалось изменить корзину. Попробуйте ещё раз.'
    if (apiResponseStatus(error) === 404) {
      try {
        await load()
        message.value = 'Позиция уже удалена из корзины.'
      } catch {
        message.value = 'Не удалось обновить корзину. Попробуйте ещё раз.'
      }
    }
  } finally {
    pending.value = false
  }
}

function changeQuantity(item: CartItem, value: number) {
  const quantity = clampQuantity(value)
  if (quantity !== item.quantity) return changeCart(() => setQuantity(item.id, quantity))
}

function commitQuantity(item: CartItem, event: Event) {
  const input = event.target as HTMLInputElement
  const quantity = input.valueAsNumber
  input.value = String(item.quantity)
  return changeQuantity(item, quantity)
}

if (import.meta.server || app.isHydrating) {
  await loadSession()
} else {
  await reload()
}
</script>

<template>
  <section class="cart-page" aria-labelledby="cart-title" :aria-busy="pending">
    <h1 id="cart-title" class="cart-heading">Корзина</h1>

    <v-alert v-if="message || !cart" role="alert" type="error" variant="tonal" class="mb-4">
      {{ message || 'Не удалось загрузить корзину.' }}
      <v-btn class="ms-2" variant="text" size="small" :loading="pending" @click="reload">Обновить</v-btn>
    </v-alert>

    <template v-if="cart?.items.length">
      <ul class="cart-items">
        <li
          v-for="item in cart.items" :key="item.id" class="cart-item"
          :class="{ 'cart-item-unavailable': !item.available, 'cart-item-repriced': oldPrices[item.id] !== undefined }"
        >
          <div class="cart-photo">
            <img
              v-if="item.image"
              :src="variants.src(item.image, 'thumb')"
              alt=""
              loading="lazy"
              @error="variants.retry(item.image, 'thumb')"
            >
            <v-icon v-else icon="mdi-image-outline" size="28" aria-hidden="true" />
          </div>
          <div class="cart-item-info">
            <NuxtLink :to="item.path" class="cart-item-name">{{ item.name }}</NuxtLink>
            <p class="cart-item-meta">Арт. {{ item.article }}</p>
            <p v-if="!item.available" class="cart-item-meta">Недоступен для заказа</p>
            <p v-else class="cart-item-meta">
              <template v-if="oldPrices[item.id] !== undefined">
                <s class="cart-old-price">{{ formatCartPrice(oldPrices[item.id]!) }}</s>
                <b class="cart-new-price">{{ formatCartPrice(item.unit_price) }}</b> за шт., цена изменилась
              </template>
              <template v-else>{{ formatCartPrice(item.unit_price) }} за шт.</template>
            </p>
          </div>
          <div class="cart-quantity">
            <v-btn
              icon="mdi-minus"
              size="small"
              variant="text"
              :aria-label="`Уменьшить количество: ${item.name}`"
              :disabled="pending || !item.available || item.quantity <= 1"
              @click="changeQuantity(item, item.quantity - 1)"
            />
            <input
              type="number"
              inputmode="numeric"
              min="1"
              max="99"
              step="1"
              :aria-label="`Количество: ${item.name}`"
              :value="item.quantity"
              :disabled="pending || !item.available"
              @change="commitQuantity(item, $event)"
              @keydown.enter.prevent="($event.target as HTMLInputElement).blur()"
            >
            <v-btn
              icon="mdi-plus"
              size="small"
              variant="text"
              :aria-label="`Увеличить количество: ${item.name}`"
              :disabled="pending || !item.available || item.quantity >= 99"
              @click="changeQuantity(item, item.quantity + 1)"
            />
          </div>
          <p v-if="item.available" class="cart-line-total">{{ formatCartPrice(item.line_total) }}</p>
          <v-btn
            class="cart-remove"
            icon="mdi-delete-outline"
            size="small"
            variant="text"
            :aria-label="`Удалить из корзины: ${item.name}`"
            :disabled="pending"
            @click="changeCart(() => remove(item.id))"
          />
        </li>
      </ul>

      <div class="cart-total">
        <span>Товары на сумму</span>
        <strong>{{ formatCartPrice(cart.total) }}</strong>
      </div>

      <OrderHelp />

      <!-- Форма зависит от профиля, способов доставки и оплаты — их знает только браузер. -->
      <ClientOnly v-if="cart.items.some(item => item.available)">
        <CheckoutForm :goods-total="cart.total" />
        <template #fallback>
          <v-progress-linear indeterminate color="primary" class="mt-8" aria-label="Загружаем оформление заказа" />
        </template>
      </ClientOnly>
    </template>

    <v-card v-else-if="cart" class="pa-5 pa-sm-6" rounded="lg" variant="flat" border>
      <p class="mb-4">Корзина пуста</p>
      <v-btn to="/catalog/" color="primary">Перейти в каталог</v-btn>
    </v-card>
  </section>
</template>

<style scoped>
.cart-page {
  max-width: 860px;
  margin-inline: auto;
}

.cart-heading {
  margin-bottom: 20px;
  font-size: clamp(1.5rem, 3vw, 2rem);
  font-weight: 750;
  line-height: 1.25;
}

.cart-items {
  display: grid;
  gap: 8px;
  padding: 0;
  list-style: none;
}

.cart-item {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr) auto minmax(92px, auto) auto;
  grid-template-areas: 'photo info quantity total remove';
  align-items: center;
  gap: 12px;
  padding: 12px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
  background: rgb(var(--v-theme-surface));
}

.cart-item-unavailable {
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-muted));
}

.cart-item-repriced {
  border-color: rgb(var(--v-theme-warning));
  box-shadow: 0 0 0 1px rgb(var(--v-theme-warning));
}

.cart-old-price {
  margin-inline-end: 4px;
}

.cart-new-price {
  color: rgb(var(--v-theme-on-surface));
}

.cart-photo {
  display: grid;
  grid-area: photo;
  height: 64px;
  overflow: hidden;
  place-items: center;
  border-radius: 8px;
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-muted));
}

.cart-photo img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.cart-item-info {
  grid-area: info;
  overflow-wrap: anywhere;
}

.cart-item-name {
  color: inherit;
  font-weight: 700;
  text-decoration: none;
}

.cart-item-name:hover,
.cart-item-name:focus-visible {
  text-decoration: underline;
}

.cart-item-meta {
  margin-top: 3px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
}

.cart-quantity {
  display: flex;
  grid-area: quantity;
  width: max-content;
  align-items: center;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 8px;
}

.cart-quantity input {
  width: 2.5rem;
  padding-block: 4px;
  appearance: textfield;
  text-align: center;
}

.cart-quantity input::-webkit-inner-spin-button,
.cart-quantity input::-webkit-outer-spin-button {
  appearance: none;
}

.cart-line-total {
  grid-area: total;
  font-weight: 750;
  text-align: right;
}

.cart-remove {
  grid-area: remove;
  color: rgb(var(--v-theme-muted));
}

.cart-total {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: flex-end;
  gap: 8px 16px;
  margin-top: 16px;
  padding: 14px 16px;
  border-radius: 12px;
  background: rgb(var(--v-theme-surface));
}

.cart-total strong {
  font-size: 1.25rem;
}

@media (max-width: 600px) {
  .cart-item {
    grid-template-columns: 50px minmax(0, 1fr) auto;
    grid-template-areas:
      'photo info remove'
      'quantity quantity total';
    gap: 8px;
    padding: 8px;
  }

  .cart-photo {
    height: 50px;
  }

  .cart-remove {
    align-self: start;
  }

  .cart-line-total {
    font-size: 0.875rem;
  }
}
</style>
