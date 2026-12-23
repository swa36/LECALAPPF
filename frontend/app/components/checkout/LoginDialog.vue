<script setup lang="ts">
import { useAccountForm, useAuth } from '~/composables/useAuth'
import { useDisplay } from 'vuetify'

/** Вход при оформлении заказа, не уходя со страницы: гостевая корзина переносится в аккаунт. */
const props = defineProps<{ email: string }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ 'signed-in': [] }>()

const { login, requestPasswordReset } = useAuth()
const { load: loadCart } = useCart()
const { smAndDown } = useDisplay()
const signIn = useAccountForm('Не удалось войти. Попробуйте ещё раз.')
const reset = useAccountForm('Не удалось отправить письмо. Попробуйте ещё раз.')

const mode = ref<'login' | 'sent'>('login')
const email = ref('')
const password = ref('')
const showPassword = ref(false)
const passwordField = useTemplateRef<{ focus: () => void }>('passwordField')

watch(open, async (value) => {
  if (!value) return
  mode.value = 'login'
  email.value = props.email.trim()
  password.value = ''
  showPassword.value = false
  signIn.errors.value = {}
  reset.errors.value = {}
  await nextTick()
  if (email.value) passwordField.value?.focus()
})

function submitLogin() {
  const validation: Record<string, string> = {}
  if (!email.value.trim()) validation.email = 'Укажите e-mail.'
  if (!password.value) validation.password = 'Введите пароль.'
  return signIn.submit(async () => {
    await login(email.value.trim(), password.value)
    password.value = ''
    // Сервер перенёс гостевую корзину в корзину покупателя: состав и цены могли измениться.
    await loadCart().catch(() => undefined)
    open.value = false
    emit('signed-in')
  }, validation)
}

function sendReset() {
  const validation: Record<string, string> = email.value.trim() ? {} : { email: 'Укажите e-mail, на который прислать ссылку.' }
  return reset.submit(async () => {
    // Ссылка из письма вернёт покупателя к оформлению вместе с этой корзиной.
    await requestPasswordReset(email.value.trim(), '/cart/')
    mode.value = 'sent'
  }, validation)
}

const errors = computed(() => ({ ...reset.errors.value, ...signIn.errors.value }))
</script>

<template>
  <v-dialog
    v-model="open"
    :fullscreen="false"
    :max-width="smAndDown ? undefined : 440"
    :transition="smAndDown ? 'dialog-bottom-transition' : 'dialog-transition'"
    :content-class="smAndDown ? 'login-dialog login-dialog--sheet' : 'login-dialog'"
    scrollable
  >
    <v-card class="login-card ym-hide-content" rounded="xl" aria-labelledby="checkout-login-title">
      <div class="login-head">
        <h2 id="checkout-login-title" class="login-title">{{ mode === 'login' ? 'Вход' : 'Проверьте почту' }}</h2>
        <v-btn icon="mdi-close" variant="tonal" size="small" aria-label="Закрыть" @click="open = false" />
      </div>

      <form v-if="mode === 'login'" method="post" novalidate @submit.prevent="submitLogin">
        <p class="login-text">Войдите, и оформление продолжится с этой корзиной. Контакты и реквизиты подставим из профиля.</p>
        <v-alert v-if="errors.form" role="alert" type="error" variant="tonal" density="compact" class="mb-3">{{ errors.form }}</v-alert>
        <v-text-field
          v-model.trim="email" label="E-mail" type="email" name="email" autocomplete="username" maxlength="254"
          variant="outlined" density="comfortable" :error-messages="errors.email"
        />
        <v-text-field
          ref="passwordField"
          v-model="password" label="Пароль" :type="showPassword ? 'text' : 'password'" name="password"
          autocomplete="current-password" variant="outlined" density="comfortable" :error-messages="errors.password"
          :append-inner-icon="showPassword ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
          @click:append-inner="showPassword = !showPassword"
        />
        <div class="login-links">
          <v-btn variant="text" size="small" color="primary-darken" :loading="reset.pending.value" @click="sendReset">Забыли пароль?</v-btn>
        </div>
        <v-btn type="submit" color="primary" size="large" block :loading="signIn.pending.value">Войти</v-btn>
        <SocialLogin next="/cart/" />
        <v-btn variant="text" color="primary-darken" block class="mt-2" @click="open = false">Указать другую почту</v-btn>
      </form>

      <div v-else role="status">
        <p class="login-text login-text--strong">Отправили ссылку для нового пароля на <b>{{ email }}</b>.</p>
        <p class="login-text">Откройте её на любом устройстве. После смены пароля вы войдёте и вернётесь к этому заказу, корзина сохранится.</p>
        <v-btn color="primary" size="large" block @click="open = false">Понятно</v-btn>
        <v-btn variant="text" color="primary-darken" block class="mt-2" @click="mode = 'login'">Вспомнил пароль</v-btn>
      </div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.login-card {
  padding: 20px 20px 24px;
}

.login-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}

.login-title {
  font-size: 1.25rem;
  font-weight: 800;
}

.login-text {
  margin-bottom: 16px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}

.login-text--strong {
  margin-bottom: 8px;
  color: inherit;
  font-size: 0.9375rem;
}

.login-links {
  display: flex;
  justify-content: flex-end;
  margin: -8px -8px 12px 0;
}

.login-links .v-btn {
  letter-spacing: normal;
}
</style>

<style>
/* На телефоне вход — шторка снизу во всю ширину. */
.login-dialog--sheet {
  align-self: flex-end;
  width: 100% !important;
  max-width: none !important;
  margin: 0 !important;
}

.login-dialog--sheet .login-card {
  border-bottom-left-radius: 0 !important;
  border-bottom-right-radius: 0 !important;
  padding-bottom: max(24px, env(safe-area-inset-bottom));
}
</style>
