<script setup lang="ts">
import { useAccountForm, useAuth } from '~/composables/useAuth'
import { authReturnPath } from '~/utils/authForm'
import { normalizePhone, PHONE_ERROR } from '~/utils/phone'

useSeoMeta({ title: 'Регистрация', robots: 'noindex, follow' })

const route = useRoute()
const router = useRouter()
const { register } = useAuth()
const { errors, pending, submit } = useAccountForm('Не удалось зарегистрироваться. Попробуйте ещё раз.')
const data = reactive({
  email: '', first_name: '', last_name: '', phone: '', password: '',
  inn: '', organization: '', personal_data_consent: false,
})
const confirmedPassword = ref('')
const loginLink = computed(() => ({
  path: '/login/',
  query: route.query.next ? { next: authReturnPath(route.query.next) } : {},
}))

function createAccount() {
  const validation: Record<string, string> = {}
  if (!normalizePhone(data.phone)) validation.phone = PHONE_ERROR
  if (data.password !== confirmedPassword.value) validation.confirm_password = 'Пароли не совпадают.'
  if (!data.personal_data_consent) validation.personal_data_consent = 'Подтвердите согласие на обработку персональных данных.'

  const next = authReturnPath(route.query.next)
  return submit(async () => {
    await register({ ...data, inn: data.inn || null, organization: data.organization || null })
    data.password = ''
    confirmedPassword.value = ''
    await router.replace(next)
  }, validation)
}
</script>

<template>
  <v-card tag="section" aria-labelledby="register-title" max-width="640" class="mx-auto pa-4 pa-sm-6 ym-hide-content" rounded="lg" variant="flat" border>
    <h1 id="register-title" class="text-h5 font-weight-bold mb-4">Регистрация</h1>

    <SocialLogin above :next="authReturnPath(route.query.next)" />
    <form method="post" @submit.prevent="createAccount">
      <v-alert v-if="errors.form" role="alert" type="error" variant="tonal" class="mb-4">{{ errors.form }}</v-alert>
      <v-defaults-provider :defaults="{ VTextField: { variant: 'outlined', density: 'comfortable' } }">
        <v-row dense>
          <v-col cols="12" sm="6">
            <v-text-field
              v-model.trim="data.email" label="E-mail" name="email" type="email" autocomplete="email"
              maxlength="150" required :error-messages="errors.email"
              hint="Почта в зоне .ru или .рф (406-ФЗ)" persistent-hint
            />
          </v-col>
          <v-col cols="12" sm="6">
            <PhoneField v-model="data.phone" required :error-messages="errors.phone" />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field
              v-model.trim="data.first_name" label="Имя" name="first_name" autocomplete="given-name"
              maxlength="150" required :error-messages="errors.first_name"
            />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field
              v-model.trim="data.last_name" label="Фамилия" name="last_name" autocomplete="family-name"
              maxlength="150" required :error-messages="errors.last_name"
            />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field
              v-model="data.password" label="Пароль" name="password" type="password" autocomplete="new-password"
              required :error-messages="errors.password"
            />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field
              v-model="confirmedPassword" label="Повторите пароль" name="confirm_password" type="password"
              autocomplete="new-password" required :error-messages="errors.confirm_password"
            />
          </v-col>
        </v-row>

        <h2 class="text-subtitle-1 font-weight-bold mt-2 mb-3">Реквизиты организации (необязательно)</h2>
        <v-row dense>
          <v-col cols="12" sm="4">
            <v-text-field v-model.trim="data.inn" label="ИНН" name="inn" inputmode="numeric" maxlength="12" :error-messages="errors.inn" />
          </v-col>
          <v-col cols="12" sm="8">
            <v-text-field
              v-model.trim="data.organization" label="Организация" name="organization" autocomplete="organization"
              maxlength="255" :error-messages="errors.organization"
            />
          </v-col>
        </v-row>
      </v-defaults-provider>

      <v-checkbox
        v-model="data.personal_data_consent" name="personal_data_consent" color="primary" density="compact"
        :error-messages="errors.personal_data_consent"
      >
        <template #label>
          <span>
            Согласен на <NuxtLink to="/policy/" target="_blank" rel="noopener" class="text-primary-darken" @click.stop>обработку персональных данных</NuxtLink>
          </span>
        </template>
      </v-checkbox>
      <v-btn type="submit" color="primary" block class="mt-2" :loading="pending">Зарегистрироваться</v-btn>
    </form>

    <div class="mt-4">
      Уже есть аккаунт? <NuxtLink :to="loginLink" class="text-primary-darken">Войти</NuxtLink>
    </div>
  </v-card>
</template>
