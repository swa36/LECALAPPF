<script setup lang="ts">
import { useAccountForm, useAuth } from '~/composables/useAuth'
import { authReturnPath } from '~/utils/authForm'

useSeoMeta({ title: 'Восстановление пароля', robots: 'noindex, follow' })

const { requestPasswordReset } = useAuth()
const { errors, pending, submit } = useAccountForm('Не удалось запросить ссылку. Попробуйте ещё раз.')
const route = useRoute()
const loginEmail = useLoginEmail()
const email = ref(loginEmail.value)
loginEmail.value = ''
const sent = ref(false)
const next = computed(() => (route.query.next ? authReturnPath(route.query.next) : undefined))
const loginLink = computed(() => ({ path: '/login/', query: next.value ? { next: next.value } : {} }))

function sendResetLink() {
  return submit(async () => {
    await requestPasswordReset(email.value, next.value)
    sent.value = true
  })
}
</script>

<template>
  <v-card tag="section" aria-labelledby="reset-title" max-width="480" class="mx-auto pa-4 pa-sm-6 ym-hide-content" rounded="lg" variant="flat" border>
    <h1 id="reset-title" class="text-h5 font-weight-bold mb-4">Восстановление пароля</h1>

    <v-alert v-if="sent" role="status" type="success" variant="tonal">
      Если аккаунт с таким e-mail существует, на него придёт письмо со ссылкой для восстановления пароля.
    </v-alert>
    <form v-else method="post" @submit.prevent="sendResetLink">
      <v-alert v-if="errors.form" role="alert" type="error" variant="tonal" class="mb-4">{{ errors.form }}</v-alert>
      <v-text-field
        v-model.trim="email" label="E-mail" name="email" type="email" autocomplete="email"
        maxlength="254" required variant="outlined" density="comfortable" :error-messages="errors.email"
      />
      <v-btn type="submit" color="primary" block :loading="pending">Отправить ссылку</v-btn>
    </form>

    <div class="mt-4">
      <NuxtLink :to="loginLink" class="text-primary-darken">Вернуться ко входу</NuxtLink>
    </div>
  </v-card>
</template>
