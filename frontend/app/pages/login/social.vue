<script setup lang="ts">
import { useAccountForm, useAuth } from '~/composables/useAuth'
import { apiResponseStatus } from '~/utils/apiError'
import { authReturnPath } from '~/utils/authForm'
import { normalizePhone, PHONE_ERROR } from '~/utils/phone'

/** Завершение входа через Яндекс ID или VK ID: данные нового покупателя, пароль существующего кабинета или почта. */
useSeoMeta({ title: 'Завершение входа', robots: 'noindex, follow' })
// На странице имя, почта и телефон из сервиса.
if (import.meta.server) useResponseHeader('Cache-Control').value = 'private, no-store'

const router = useRouter()
const { socialPending, socialEmail, socialComplete, socialLink } = useAuth()
const { errors, pending: sending, submit } = useAccountForm('Не удалось войти. Попробуйте ещё раз.')
const loginEmail = useLoginEmail()

const { data: attempt, error: loadError, refresh } = await useAsyncData('social-pending', async () => {
  try {
    return await socialPending()
  } catch (error) {
    if (apiResponseStatus(error) === 404) return null
    throw error
  }
})

const email = ref('')
const form = reactive({ first_name: '', last_name: '', phone: '' })
const code = ref('')
const password = ref('')
const consent = ref(false)
const changingEmail = ref(false)
const mode = computed(() => (changingEmail.value ? 'email' : attempt.value?.mode))
const title = computed(() => ({
  register: 'Создание кабинета', link: 'Кабинет уже есть', email: 'Укажите почту', code: 'Подтвердите почту',
})[mode.value ?? 'register'])
const next = computed(() => authReturnPath(attempt.value?.next))
const resetLink = computed(() => ({ path: '/password-reset/', query: { next: next.value } }))

// Форму заполняем один раз: повторная загрузка шага не должна стирать исправления покупателя.
watch(attempt, (value, previous) => {
  if (!value || previous) return
  form.first_name = value.first_name
  form.last_name = value.last_name
  form.phone = value.phone
}, { immediate: true })

async function step(action: () => Promise<void>) {
  try {
    await action()
  } catch (error) {
    // 409 — шаг сменился (почту успели зарегистрировать), 404 — время вышло.
    if ([404, 409].includes(apiResponseStatus(error) ?? 0)) await refresh()
    throw error
  }
}

function sendEmail() {
  return submit(() => step(async () => {
    attempt.value = await socialEmail(email.value)
    changingEmail.value = false
    code.value = ''
  }), email.value ? {} : { email: 'Укажите e-mail.' })
}

function createAccount() {
  const validation: Record<string, string> = {}
  if (!form.first_name) validation.first_name = 'Укажите имя.'
  if (!form.last_name) validation.last_name = 'Укажите фамилию.'
  if (!normalizePhone(form.phone)) validation.phone = PHONE_ERROR
  if (mode.value === 'code' && !code.value.trim()) validation.code = 'Введите код из письма.'
  if (!consent.value) validation.personal_data_consent = 'Подтвердите согласие на обработку персональных данных.'
  const target = next.value
  return submit(() => step(async () => {
    await socialComplete({ ...form, personal_data_consent: consent.value, code: code.value })
    await router.replace(target)
  }), validation)
}

function linkAccount() {
  const target = next.value
  return submit(() => step(async () => {
    await socialLink(password.value)
    password.value = ''
    await router.replace(target)
  }), password.value ? {} : { password: 'Введите пароль.' })
}

function changeEmail() {
  // При повторе кода почта та же, для замены поле лучше пустое.
  email.value = attempt.value?.mode === 'code' ? attempt.value.email : ''
  errors.value = {}
  changingEmail.value = true
}

function keepEmail() {
  errors.value = {}
  changingEmail.value = false
}

function rememberEmail() {
  loginEmail.value = attempt.value?.email ?? ''
}
</script>

<template>
  <v-card tag="section" aria-labelledby="social-title" max-width="480" class="mx-auto pa-4 pa-sm-6 ym-hide-content" rounded="lg" variant="flat" border>
    <template v-if="!attempt">
      <h1 id="social-title" class="text-h5 font-weight-bold mb-4">Вход не завершён</h1>
      <p class="mb-4">{{ loadError ? 'Не удалось загрузить данные. Обновите страницу.' : 'Время на вход истекло или вход уже выполнен.' }}</p>
      <v-btn to="/login/" color="primary" block>Начать вход заново</v-btn>
    </template>

    <template v-else>
      <h1 id="social-title" class="text-h5 font-weight-bold mb-4">{{ title }}</h1>
      <v-alert v-if="errors.form" role="alert" type="error" variant="tonal" class="mb-4">{{ errors.form }}</v-alert>

      <form v-if="mode === 'email'" method="post" novalidate @submit.prevent="sendEmail">
        <p v-if="changingEmail" class="mb-4">Отправим на новую почту код. На неё же придут письма о заказах.</p>
        <p v-else-if="attempt.email" class="mb-4">
          С почтой <b class="text-break">{{ attempt.email }}</b> нельзя зарегистрироваться: закон № 406-ФЗ разрешает только
          российские почтовые сервисы. Укажите почту в зоне .ru или .рф, отправим на неё код.
        </p>
        <p v-else class="mb-4">{{ attempt.provider_name }} не передал вашу почту. Укажите её: отправим код, а потом письма о заказах.</p>
        <v-text-field
          v-model.trim="email" label="E-mail" name="email" type="email" autocomplete="email" maxlength="150"
          variant="outlined" density="comfortable" :error-messages="errors.email"
          hint="Почта в зоне .ru или .рф (406-ФЗ)" persistent-hint
        />
        <v-btn type="submit" color="primary" block class="mt-4" :loading="sending">Продолжить</v-btn>
        <v-btn v-if="changingEmail" variant="text" color="primary-darken" block class="mt-2" @click="keepEmail">
          Оставить {{ attempt.email }}
        </v-btn>
      </form>

      <form v-else-if="mode === 'link'" method="post" novalidate @submit.prevent="linkAccount">
        <p class="mb-4">
          Почта <b class="text-break">{{ attempt.email }}</b> уже зарегистрирована на сайте. Введите пароль один раз,
          и дальше сможете входить через {{ attempt.provider_name }}.
        </p>
        <input type="hidden" name="username" autocomplete="username" :value="attempt.email">
        <v-text-field
          v-model="password" label="Пароль" name="password" type="password" autocomplete="current-password"
          variant="outlined" density="comfortable" :error-messages="errors.password"
        />
        <NuxtLink :to="resetLink" class="text-primary-darken" @click="rememberEmail">Не помню пароль или не задавал его</NuxtLink>
        <v-btn type="submit" color="primary" block class="mt-4" :loading="sending">Войти и привязать</v-btn>
      </form>

      <form v-else method="post" novalidate @submit.prevent="createAccount">
        <template v-if="mode === 'code'">
          <p class="mb-4">Отправили код на <b class="text-break">{{ attempt.email }}</b>. Письмо может попасть в «Спам».</p>
          <v-text-field
            v-model.trim="code" label="Код из письма" name="code" inputmode="numeric" autocomplete="one-time-code"
            maxlength="6" variant="outlined" density="comfortable" :error-messages="errors.code"
          />
        </template>
        <p v-else class="mb-4">
          Проверьте данные из {{ attempt.provider_name }} и при необходимости исправьте. Почта:
          <b class="text-break">{{ attempt.email }}</b>.
        </p>
        <v-text-field
          v-model.trim="form.first_name" label="Имя" name="first_name" autocomplete="given-name" maxlength="150"
          variant="outlined" density="comfortable" :error-messages="errors.first_name"
        />
        <v-text-field
          v-model.trim="form.last_name" label="Фамилия" name="last_name" autocomplete="family-name" maxlength="150"
          variant="outlined" density="comfortable" :error-messages="errors.last_name"
        />
        <PhoneField v-model="form.phone" variant="outlined" density="comfortable" :error-messages="errors.phone" />
        <v-checkbox
          v-model="consent" name="personal_data_consent" color="primary" density="compact"
          :error-messages="errors.personal_data_consent"
        >
          <template #label>
            <span>
              Согласен на <NuxtLink to="/policy/" target="_blank" rel="noopener" class="text-primary-darken" @click.stop>обработку персональных данных</NuxtLink>
            </span>
          </template>
        </v-checkbox>
        <v-btn type="submit" color="primary" block class="mt-2" :loading="sending">Создать кабинет</v-btn>
        <v-btn variant="text" color="primary-darken" block class="mt-2" @click="changeEmail">
          {{ mode === 'code' ? 'Другая почта или новый код' : 'Указать другую почту' }}
        </v-btn>
      </form>
    </template>
  </v-card>
</template>
