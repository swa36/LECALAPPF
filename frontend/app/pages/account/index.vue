<script setup lang="ts">
import { useAccountForm, useAuth } from '~/composables/useAuth'
import type { components } from '~/types/api'
import { formatCartPrice } from '~/utils/cart'
import { orderStatusLabel, paymentMethodLabel } from '~/utils/orders'
import { normalizePhone, PHONE_ERROR } from '~/utils/phone'

definePageMeta({ middleware: 'account' })
useSeoMeta({ title: 'Личный кабинет', robots: 'noindex, follow' })

const router = useRouter()
const { me, updateProfile, changePassword, requestPasswordReset, logout } = useAuth()
const logoutForm = useAccountForm('Не удалось выйти. Попробуйте ещё раз.')
const profileForm = useAccountForm('Не удалось сохранить профиль. Попробуйте ещё раз.')
const passwordForm = useAccountForm('Не удалось изменить пароль. Попробуйте ещё раз.')

const tab = ref('orders')
const api = useStorefrontApi()
const { data: orders, error: ordersError, refresh: reloadOrders, status: ordersStatus } = useLazyAsyncData(
  'account-orders',
  () => api.get<components['schemas']['SiteOrderSummary'][]>('/api/v1/orders/'),
)
const profile = reactive({ first_name: '', last_name: '', phone: '', inn: '', organization: '' })
const passwords = reactive({ old_password: '', new_password: '', confirm_password: '' })
const profileSaved = ref(false)
const passwordSaved = ref(false)
const passwordLinkSent = ref(false)

watch(me, (user) => {
  if (!user) return
  profile.first_name = user.first_name
  profile.last_name = user.last_name
  profile.phone = user.phone
  profile.inn = user.inn ?? ''
  profile.organization = user.organization ?? ''
}, { immediate: true })

function saveProfile() {
  profileSaved.value = false
  const validation: Record<string, string> = normalizePhone(profile.phone) ? {} : { phone: PHONE_ERROR }
  return profileForm.submit(async () => {
    const data: components['schemas']['PatchedProfile'] = {
      ...profile,
      inn: profile.inn || null,
      organization: profile.organization || null,
    }
    await updateProfile(data)
    profileSaved.value = true
  }, validation)
}

function savePassword() {
  passwordSaved.value = false
  const { old_password, new_password, confirm_password } = passwords
  const validation: Record<string, string> = {}
  if (new_password !== confirm_password) validation.confirm_password = 'Пароли не совпадают.'

  return passwordForm.submit(async () => {
    await changePassword({ old_password, new_password })
    passwords.old_password = ''
    passwords.new_password = ''
    passwords.confirm_password = ''
    passwordSaved.value = true
  }, validation)
}

/** Кабинет создан через Яндекс ID: первый пароль задаётся по ссылке из письма. */
function sendPasswordLink() {
  return passwordForm.submit(async () => {
    await requestPasswordReset(me.value!.email)
    passwordLinkSent.value = true
  })
}

function signOut() {
  return logoutForm.submit(async () => {
    await logout()
    await router.replace('/login/')
  })
}
</script>

<template>
  <section v-if="me" aria-labelledby="account-title" class="account ym-hide-content">
    <div class="d-flex flex-wrap justify-space-between align-center ga-3 mb-4">
      <h1 id="account-title" class="text-h5 font-weight-bold">Личный кабинет</h1>
      <v-btn variant="tonal" prepend-icon="mdi-logout" :loading="logoutForm.pending.value" @click="signOut">Выйти</v-btn>
    </div>
    <v-alert v-if="logoutForm.errors.value.form" role="alert" type="error" variant="tonal" class="mb-4">
      {{ logoutForm.errors.value.form }}
    </v-alert>

    <v-card rounded="lg" variant="flat" border>
      <v-tabs v-model="tab" color="primary-darken" aria-label="Разделы кабинета">
        <v-tab value="orders">Заказы</v-tab>
        <v-tab value="profile">Профиль</v-tab>
        <v-tab value="password">Пароль</v-tab>
      </v-tabs>
      <v-divider />

      <v-tabs-window v-model="tab" class="pa-4 pa-sm-6">
        <v-tabs-window-item value="orders">
          <v-progress-linear v-if="ordersStatus === 'pending'" indeterminate color="primary" />
          <v-alert v-else-if="ordersError" type="error" variant="tonal" role="alert">
            Не удалось загрузить заказы.
            <v-btn class="ms-2" variant="text" size="small" @click="reloadOrders()">Обновить</v-btn>
          </v-alert>
          <p v-else-if="!orders?.length" class="text-muted">Заказов пока нет.</p>
          <ul v-else class="account-orders">
            <li v-for="order in orders" :key="order.number">
              <NuxtLink :to="`/account/orders/${order.number}/`" class="account-order-number">{{ order.number }}</NuxtLink>
              <span class="text-muted">{{ new Date(order.created_at).toLocaleDateString('ru-RU') }}</span>
              <span>{{ paymentMethodLabel(order.payment_method) }}</span>
              <span>{{ orderStatusLabel(order.status, order.payment_method) }}</span>
              <strong>{{ formatCartPrice(order.total) }}</strong>
            </li>
          </ul>
        </v-tabs-window-item>

        <v-tabs-window-item value="profile">
          <dl class="d-flex flex-wrap ga-4 mb-5">
            <div class="text-break">
              <dt class="text-caption text-muted">E-mail</dt>
              <dd>{{ me.email }}</dd>
            </div>
            <div>
              <dt class="text-caption text-muted">Тип цены</dt>
              <dd>{{ me.price_type_label }}</dd>
            </div>
          </dl>

          <form method="post" @submit.prevent="saveProfile">
            <v-alert v-if="profileForm.errors.value.form" role="alert" type="error" variant="tonal" class="mb-4">
              {{ profileForm.errors.value.form }}
            </v-alert>
            <v-alert v-if="profileSaved" role="status" type="success" variant="tonal" class="mb-4">Профиль сохранён.</v-alert>
            <v-defaults-provider :defaults="{ VTextField: { variant: 'outlined', density: 'comfortable' } }">
              <v-row dense>
                <v-col cols="12" sm="6">
                  <v-text-field
                    v-model.trim="profile.first_name" label="Имя" name="first_name" autocomplete="given-name"
                    maxlength="150" required :error-messages="profileForm.errors.value.first_name"
                  />
                </v-col>
                <v-col cols="12" sm="6">
                  <v-text-field
                    v-model.trim="profile.last_name" label="Фамилия" name="last_name" autocomplete="family-name"
                    maxlength="150" required :error-messages="profileForm.errors.value.last_name"
                  />
                </v-col>
                <v-col cols="12" sm="8">
                  <PhoneField v-model="profile.phone" required :error-messages="profileForm.errors.value.phone" />
                </v-col>
              </v-row>

              <h2 class="text-subtitle-1 font-weight-bold mt-2 mb-3">Реквизиты организации (необязательно)</h2>
              <v-row dense>
                <v-col cols="12" sm="4">
                  <v-text-field
                    v-model.trim="profile.inn" label="ИНН" name="inn" inputmode="numeric" maxlength="12"
                    :error-messages="profileForm.errors.value.inn"
                  />
                </v-col>
                <v-col cols="12" sm="8">
                  <v-text-field
                    v-model.trim="profile.organization" label="Организация" name="organization" autocomplete="organization"
                    maxlength="255" :error-messages="profileForm.errors.value.organization"
                  />
                </v-col>
              </v-row>
            </v-defaults-provider>
            <v-btn type="submit" color="primary" :loading="profileForm.pending.value">Сохранить профиль</v-btn>
          </form>
        </v-tabs-window-item>

        <v-tabs-window-item value="password">
          <v-alert v-if="passwordForm.errors.value.form" role="alert" type="error" variant="tonal" class="mb-4">
            {{ passwordForm.errors.value.form }}
          </v-alert>
          <v-alert v-if="passwordSaved" role="status" type="success" variant="tonal" class="mb-4">Пароль изменён.</v-alert>
          <template v-if="!me.has_password">
            <v-alert v-if="passwordLinkSent" role="status" type="success" variant="tonal">
              Отправили ссылку на {{ me.email }}. Откройте её, чтобы задать пароль.
            </v-alert>
            <template v-else>
              <p class="mb-4">Пароля пока нет: вы входите через внешний сервис. Задайте его, если хотите входить и по e-mail.</p>
              <v-btn color="primary" :loading="passwordForm.pending.value" @click="sendPasswordLink">Прислать ссылку на почту</v-btn>
            </template>
          </template>
          <form v-else method="post" class="password-form" @submit.prevent="savePassword">
            <input type="hidden" name="username" autocomplete="username" :value="me.email">
            <v-text-field
              v-model="passwords.old_password" label="Текущий пароль" name="old_password" type="password"
              autocomplete="current-password" required variant="outlined" density="comfortable"
              :error-messages="passwordForm.errors.value.old_password"
            />
            <v-text-field
              v-model="passwords.new_password" label="Новый пароль" name="new_password" type="password"
              autocomplete="new-password" required variant="outlined" density="comfortable"
              :error-messages="passwordForm.errors.value.new_password"
            />
            <v-text-field
              v-model="passwords.confirm_password" label="Повторите пароль" name="confirm_password" type="password"
              autocomplete="new-password" required variant="outlined" density="comfortable"
              :error-messages="passwordForm.errors.value.confirm_password"
            />
            <v-btn type="submit" color="primary" :loading="passwordForm.pending.value">Изменить пароль</v-btn>
          </form>
        </v-tabs-window-item>
      </v-tabs-window>
    </v-card>
  </section>
</template>

<style scoped>
.account-orders {
  display: grid;
  gap: 8px;
  padding: 0;
  list-style: none;
}

.account-orders li {
  display: grid;
  grid-template-columns: minmax(110px, auto) auto 1fr auto auto;
  gap: 4px 16px;
  align-items: baseline;
  padding: 10px 0;
  border-bottom: 1px solid rgb(var(--v-border-color));
}

.account-order-number {
  color: rgb(var(--v-theme-primary-darken));
  font-weight: 700;
  white-space: nowrap;
}

/* Телефон: номер и дата, ниже статус, ниже способ оплаты и сумма. */
@media (max-width: 600px) {
  .account-orders li {
    grid-template-areas:
      "number date"
      "status status"
      "method total";
    grid-template-columns: 1fr auto;
  }

  .account-orders li > :nth-child(1) { grid-area: number; }
  .account-orders li > :nth-child(2) { grid-area: date; }
  .account-orders li > :nth-child(3) { grid-area: method; }
  .account-orders li > :nth-child(4) { grid-area: status; }
  .account-orders li > :nth-child(5) { grid-area: total; }
}

.account {
  max-width: 760px;
  margin-inline: auto;
}

.password-form {
  max-width: 420px;
}
</style>
