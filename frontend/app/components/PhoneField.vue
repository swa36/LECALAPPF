<script setup lang="ts">
import {
  detectPhoneCountry, formatNationalPhone, formatPhone, nationalDigits, PHONE_COUNTRIES, phoneDial, phonePlaceholder,
  phoneSpec, type PhoneCountry,
} from '~/utils/phone'

/** Телефон с выбором страны (Россия, Казахстан, Беларусь) и маской; в модели — номер по маске. */
defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<{ label?: string, name?: string }>(), { label: 'Телефон', name: 'phone' })
const model = defineModel<string>({ default: '' })

const country = ref<PhoneCountry>(detectPhoneCountry(model.value) ?? 'RU')
const spec = computed(() => phoneSpec(country.value))

watch(model, (value, previous) => {
  const text = value ?? ''
  // Номер из профиля или вставленный целиком: страну берём из него.
  const detected = detectPhoneCountry(text)
  if (detected && (!previous || phoneDial(text) !== spec.value.dial)) country.value = detected
  const formatted = formatPhone(country.value, text)
  if (formatted !== text) model.value = formatted
}, { immediate: true })

function chooseCountry(code: PhoneCountry) {
  if (code === country.value) return
  const national = nationalDigits(country.value, model.value ?? '')
  country.value = code
  model.value = national ? formatNationalPhone(code, national) : ''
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
