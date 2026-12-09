<script setup lang="ts">
import { useAccountForm, useAuth } from '~/composables/useAuth'

useSeoMeta({ title: 'Новый пароль', robots: 'noindex, follow' })

if (import.meta.server) {
  useResponseHeader('Referrer-Policy').value = 'no-referrer'
  useResponseHeader('Cache-Control').value = 'private, no-store'
}

// При переходе между ссылками форма и её результат должны сбрасываться.
definePageMeta({ key: route => route.path + JSON.stringify([route.query.uid, route.query.token]) })

const route = useRoute()
const { confirmPasswordReset } = useAuth()
const { errors, pending, submit } = useAccountForm('Не удалось сохранить пароль. Попробуйте ещё раз.')
const password = ref('')
const confirmedPassword = ref('')
const saved = ref(false)
const { uid, token } = route.query
const invalidLink = 'Ссылка для сброса пароля недействительна или устарела.'
const missingCredentials = typeof uid !== 'string' || !uid || typeof token !== 'string' || !token

function savePassword() {
  if (missingCredentials) return
  return submit(async () => {
    await confirmPasswordReset({ uid, token, new_password: password.value })
    password.value = ''
    confirmedPassword.value = ''
    saved.value = true
  }, password.value === confirmedPassword.value ? {} : { confirm_password: 'Пароли не совпадают.' })
}
</script>

<template>
  <v-card tag="section" aria-labelledby="new-password-title" max-width="480" class="mx-auto pa-4 pa-sm-6" rounded="lg" variant="flat" border>
    <h1 id="new-password-title" class="text-h5 font-weight-bold mb-4">Новый пароль</h1>

    <div v-if="saved">
      <v-alert role="status" type="success" variant="tonal" class="mb-4">Пароль сохранён.</v-alert>
      <v-btn to="/login/" color="primary" block>Войти</v-btn>
    </div>
    <div v-else-if="missingCredentials || errors.uid || errors.token">
      <v-alert role="alert" type="error" variant="tonal" class="mb-4">{{ invalidLink }}</v-alert>
      <NuxtLink to="/password-reset/" class="text-primary-darken">Запросить новую ссылку</NuxtLink>
    </div>
    <form v-else method="post" @submit.prevent="savePassword">
      <v-alert v-if="errors.form" role="alert" type="error" variant="tonal" class="mb-4">{{ errors.form }}</v-alert>
      <v-text-field
        v-model="password" label="Новый пароль" name="new_password" type="password" autocomplete="new-password"
        required variant="outlined" density="comfortable" :error-messages="errors.new_password"
      />
      <v-text-field
        v-model="confirmedPassword" label="Повторите пароль" name="confirm_password" type="password"
        autocomplete="new-password" required variant="outlined" density="comfortable" :error-messages="errors.confirm_password"
      />
      <v-btn type="submit" color="primary" block :loading="pending">Сохранить пароль</v-btn>
    </form>
  </v-card>
</template>
