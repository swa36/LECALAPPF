<script setup lang="ts">
import {
  detectPhoneCountry, formatNationalPhone, formatPhone, nationalDigits, PHONE_COUNTRIES, phoneCountryFor,
  phonePlaceholder, phoneSpec, type PhoneCountry,
} from '~/utils/phone'

/** Телефон с выбором страны (Россия, Казахстан, Беларусь) и маской; в модели — номер по маске. */
defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<{ label?: string, name?: string }>(), { label: 'Телефон', name: 'phone' })
const model = defineModel<string>({ default: '' })

const country = ref<PhoneCountry>(detectPhoneCountry(model.value) ?? 'RU')
const spec = computed(() => phoneSpec(country.value))

// После ручного выбора страны номер не должен тут же вернуть прежнюю страну.
let keepChosenCountry = false
// Страна выбрана в меню; иначе её определил номер, и пустое поле возвращает Россию.
let chosenByHand = false

watch(model, (value) => {
  const text = value ?? ''
  // Страну решает набранный номер: +375 и 80 — Беларусь, +7 7… и 87 — Казахстан, +7 9… и 89 — Россия.
  if (!text && !chosenByHand) country.value = 'RU'
  else if (!keepChosenCountry) country.value = phoneCountryFor(country.value, text)
  keepChosenCountry = false
  const formatted = formatPhone(country.value, text)
  if (formatted !== text) model.value = formatted
}, { immediate: true })

function chooseCountry(code: PhoneCountry) {
  if (code === country.value) return
  const national = nationalDigits(country.value, model.value ?? '')
  country.value = code
  chosenByHand = true
  const value = national ? formatNationalPhone(code, national) : ''
  keepChosenCountry = value !== model.value
  model.value = value
}
</script>

<template>
  <v-text-field
    v-bind="$attrs"
    v-model="model"
    :label="props.label"
    :name="props.name"
    type="tel"
    inputmode="tel"
    autocomplete="tel"
    maxlength="24"
    :placeholder="phonePlaceholder(country)"
  >
    <template #prepend-inner>
      <v-menu location="bottom start">
        <template #activator="{ props: menu }">
          <button
            v-bind="menu"
            type="button"
            class="phone-country"
            :aria-label="`Страна телефона: ${spec.name}. Изменить`"
            @mousedown.stop
          >
            {{ spec.code }}
            <v-icon icon="mdi-menu-down" size="18" aria-hidden="true" />
          </button>
        </template>
        <v-list density="compact" :aria-label="'Страна телефона'">
          <v-list-item
            v-for="item in PHONE_COUNTRIES"
            :key="item.code"
            :active="item.code === country"
            @click="chooseCountry(item.code)"
          >
            <v-list-item-title>{{ item.name }} <span class="text-muted">+{{ item.dial }}</span></v-list-item-title>
          </v-list-item>
        </v-list>
      </v-menu>
    </template>
  </v-text-field>
</template>

<style scoped>
.phone-country {
  display: inline-flex;
  align-items: center;
  gap: 1px;
  margin-inline-end: 6px;
  padding: 4px 2px 4px 6px;
  border-radius: 6px;
  font-size: 0.875rem;
  font-weight: 650;
  color: rgb(var(--v-theme-on-surface));
}

.phone-country:hover {
  background: rgba(var(--v-theme-on-surface), 0.06);
}

.phone-country:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: 1px;
}
</style>
