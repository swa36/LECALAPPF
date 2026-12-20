<script setup lang="ts">
import { useAccountForm, useAuth } from '~/composables/useAuth'
import { authReturnPath } from '~/utils/authForm'
import { withoutSecretQuery } from '~/utils/metrika'

useSeoMeta({ title: 'Новый пароль', robots: 'noindex, follow' })

if (import.meta.server) {
  useResponseHeader('Referrer-Policy').value = 'no-referrer'
  useResponseHeader('Cache-Control').value = 'private, no-store'
}

const route = useRoute()
const router = useRouter()
const { confirmPasswordReset } = useAuth()
const { errors, pending, submit } = useAccountForm('Не удалось сохранить пароль. Попробуйте ещё раз.')
const password = ref('')
const confirmedPassword = ref('')
const saved = ref(false)
const uid = ref('')
const token = ref('')
const cart = ref('')
const next = computed(() => (route.query.next ? authReturnPath(route.query.next) : null))
const invalidLink = 'Ссылка для сброса пароля недействительна или устарела.'
const missingCredentials = computed(() => !uid.value || !token.value)

// uid и token из письма держим в состоянии страницы, а из адреса убираем после монтирования:
// адрес видят Метрика и история браузера. Новая ссылка из письма сбрасывает форму и её результат.
function readCredentials() {
  if (!withoutSecretQuery(route.query)) return false
  const { uid: nextUid, token: nextToken, cart: nextCart } = route.query
  uid.value = typeof nextUid === 'string' ? nextUid : ''
  token.value = typeof nextToken === 'string' ? nextToken : ''
  cart.value = typeof nextCart === 'string' ? nextCart : ''
  password.value = ''
  confirmedPassword.value = ''
  saved.value = false
  errors.value = {}
  return true
}

function dropCredentialsFromUrl() {
  const query = withoutSecretQuery(route.query)
  if (query) void router.replace({ path: route.path, query })
}

readCredentials()
onMounted(dropCredentialsFromUrl)
watch(() => route.query, () => {
  if (readCredentials()) dropCredentialsFromUrl()
})

function savePassword() {
  if (missingCredentials.value) return
  return submit(async () => {
    await confirmPasswordReset({
      uid: uid.value, token: token.value, new_password: password.value, ...(cart.value ? { cart: cart.value } : {}),
    })
    password.value = ''
    confirmedPassword.value = ''
    // Сервер уже выполнил вход и перенёс корзину гостя: возвращаем туда, откуда пришли (корзина).
    if (next.value) await router.replace(next.value)
    else saved.value = true
  }, password.value === confirmedPassword.value ? {} : { confirm_password: 'Пароли не совпадают.' })
}
</script>

<template>
  <v-card tag="section" aria-labelledby="new-password-title" max-width="480" class="mx-auto pa-4 pa-sm-6 ym-hide-content" rounded="lg" variant="flat" border>
    <h1 id="new-password-title" class="text-h5 font-weight-bold mb-4">Новый пароль</h1>

    <div v-if="saved">
      <v-alert role="status" type="success" variant="tonal" class="mb-4">Пароль сохранён, вы вошли в личный кабинет.</v-alert>
      <v-btn to="/account/" color="primary" block>Перейти в личный кабинет</v-btn>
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
