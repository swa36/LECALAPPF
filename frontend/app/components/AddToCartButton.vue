<script setup lang="ts">
import type { components } from '~/types/api'
import { fieldErrors } from '~/utils/authForm'

const props = defineProps<{
  item: components['schemas']['CartItemReference']
  disabled?: boolean
}>()
const { cart, add } = useCart()
const pending = ref(false)
const message = ref('')
const inCart = computed(() => cart.value?.items.some(item =>
  item.product_slug === props.item.product && item.applicability_id === props.item.applicability,
))

async function addItem() {
  if (pending.value || props.disabled) return
  pending.value = true
  message.value = ''
  try {
    await add(props.item.product, props.item.applicability)
  } catch (error) {
    const errors = fieldErrors((error as { data?: unknown } | null)?.data)
    message.value = errors.product ?? errors.applicability ?? errors.form ?? 'Не удалось добавить товар. Попробуйте ещё раз.'
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <div class="add-to-cart">
    <v-btn v-if="inCart" to="/cart/" variant="tonal" color="primary-darken" block size="small">
      В корзине ✓
    </v-btn>
    <v-btn v-else type="button" color="primary" block size="small" :loading="pending" :disabled="disabled" @click="addItem">
      В корзину
    </v-btn>
    <p v-if="message && !inCart" role="alert" class="text-error mt-2">{{ message }}</p>
  </div>
</template>

<style scoped>
.add-to-cart :deep(.v-btn) {
  min-height: 36px;
  padding-inline: 8px;
  font-weight: 700;
  letter-spacing: normal;
  text-transform: none;
}

.add-to-cart p {
  font-size: 0.8125rem;
  overflow-wrap: anywhere;
}
</style>
