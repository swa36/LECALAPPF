<script setup lang="ts">
import { useAccountForm, useAuth } from '~/composables/useAuth'
import type { components } from '~/types/api'

definePageMeta({ middleware: 'account' })
useSeoMeta({ title: 'Личный кабинет', robots: 'noindex, follow' })

const router = useRouter()
const { me, updateProfile, changePassword, logout } = useAuth()
const logoutForm = useAccountForm('Не удалось выйти. Попробуйте ещё раз.')
const profileForm = useAccountForm('Не удалось сохранить профиль. Попробуйте ещё раз.')
const passwordForm = useAccountForm('Не удалось изменить пароль. Попробуйте ещё раз.')

const tab = ref('orders')
const profile = reactive({ first_name: '', last_name: '', phone: '', inn: '', organization: '' })
const passwords = reactive({ old_password: '', new_password: '', confirm_password: '' })
const profileSaved = ref(false)
const passwordSaved = ref(false)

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
  return profileForm.submit(async () => {
    const data: components['schemas']['PatchedProfile'] = {
      ...profile,
      inn: profile.inn || null,
      organization: profile.organization || null,
    }
    await updateProfile(data)
    profileSaved.value = true
  })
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

function signOut() {
  return logoutForm.submit(async () => {
    await logout()
    await router.replace('/login/')
  })
}
</script>

<template>
  <section v-if="me" aria-labelledby="account-title" class="account">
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
          <p class="text-muted">Список заказов пока недоступен.</p>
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
                  <v-text-field
                    v-model.trim="profile.phone" label="Телефон" name="phone" type="tel" autocomplete="tel"
                    placeholder="+7 900 123-45-67" maxlength="40" required :error-messages="profileForm.errors.value.phone"
                  />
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
          <form method="post" class="password-form" @submit.prevent="savePassword">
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
.account {
  max-width: 760px;
  margin-inline: auto;
}

.password-form {
  max-width: 420px;
}
</style>
