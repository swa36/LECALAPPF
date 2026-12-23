<script setup lang="ts">
import { useAccountForm, useAuth } from '~/composables/useAuth'
import { authReturnPath, socialLoginError } from '~/utils/authForm'

useSeoMeta({ title: 'Вход', robots: 'noindex, follow' })

const route = useRoute()
const router = useRouter()
const { login } = useAuth()
const { errors, pending, submit } = useAccountForm('Не удалось войти. Попробуйте ещё раз.')
const loginEmail = useLoginEmail()
const email = ref(loginEmail.value)
loginEmail.value = ''
const password = ref('')
const socialError = computed(() => socialLoginError(route.query.social_error))
const returnQuery = computed(() => (route.query.next ? { next: authReturnPath(route.query.next) } : {}))
const registrationLink = computed(() => ({ path: '/register/', query: returnQuery.value }))
// Адрес возврата идёт через письмо сброса пароля: после смены пароля покупатель вернётся к заказу.
const resetLink = computed(() => ({ path: '/password-reset/', query: returnQuery.value }))

function rememberEmail() {
  loginEmail.value = email.value.trim()
}

function signIn() {
  const next = authReturnPath(route.query.next)
  return submit(async () => {
    await login(email.value, password.value)
    password.value = ''
    await router.replace(next)
  })
}
</script>

<template>
  <v-card tag="section" aria-labelledby="login-title" max-width="480" class="mx-auto pa-4 pa-sm-6 ym-hide-content" rounded="lg" variant="flat" border>
    <h1 id="login-title" class="text-h5 font-weight-bold mb-4">Вход</h1>

    <v-alert v-if="socialError && !errors.form" role="alert" type="warning" variant="tonal" class="mb-4">{{ socialError }}</v-alert>
    <form method="post" @submit.prevent="signIn">
      <v-alert v-if="errors.form" role="alert" type="error" variant="tonal" class="mb-4">{{ errors.form }}</v-alert>
      <v-text-field
        v-model.trim="email" label="E-mail" type="email" name="email" autocomplete="username"
        maxlength="254" required variant="outlined" density="comfortable" :error-messages="errors.email"
      />
      <v-text-field
        v-model="password" label="Пароль" type="password" name="password" autocomplete="current-password"
        required variant="outlined" density="comfortable" :error-messages="errors.password"
      />
      <NuxtLink :to="resetLink" class="text-primary-darken" @click="rememberEmail">Восстановить пароль</NuxtLink>
      <v-btn type="submit" color="primary" block class="mt-4" :loading="pending">Войти</v-btn>
    </form>
    <SocialLogin :next="authReturnPath(route.query.next)" />

    <div class="mt-4">
      <NuxtLink :to="registrationLink" class="text-primary-darken">Зарегистрироваться</NuxtLink>
    </div>
  </v-card>
</template>
