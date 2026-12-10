<script setup lang="ts">
import { apiResponseStatus } from '~/utils/apiError'
import { fieldErrors } from '~/utils/authForm'
import { validateInquiry, type InquiryKind } from '~/utils/inquiry'

const props = defineProps<{ kind: InquiryKind; title?: string; message?: string }>()

const api = useStorefrontApi()
const { me } = useAuth()

const form = reactive({ name: '', phone: '', email: '', company: '', city: '', message: props.message ?? '' })
const consent = ref(false)
const website = ref('')
const errors = ref<Record<string, string>>({})
const pending = ref(false)
const sent = ref(false)

const wholesale = computed(() => props.kind === 'wholesale')
const title = computed(() => props.title ?? (wholesale.value ? 'Заявка для оптовиков' : 'Напишите нам'))

watch(me, (user) => {
  if (!user) return
  form.name ||= [user.first_name, user.last_name].filter(Boolean).join(' ')
  form.email ||= user.email
  form.phone ||= user.phone
  form.company ||= user.organization ?? ''
}, { immediate: true })

async function submit() {
  if (pending.value) return
  errors.value = validateInquiry({ ...form, personal_data_consent: consent.value })
  if (Object.keys(errors.value).length) return

  pending.value = true
  try {
    await api.get<void>('/api/v1/account/csrf/')
    await api.request<void>('/api/v1/inquiries/', {
      method: 'POST',
      body: { kind: props.kind, ...form, personal_data_consent: consent.value, website: website.value },
    })
    sent.value = true
  } catch (error) {
    const status = apiResponseStatus(error)
    if (status === 429) {
      errors.value = { form: 'Заявок с вашего адреса слишком много. Позвоните нам или попробуйте через час.' }
    } else {
      const messages = status === 400 ? fieldErrors((error as { data?: unknown }).data) : {}
      errors.value = Object.keys(messages).length ? messages : { form: 'Не удалось отправить заявку. Попробуйте ещё раз.' }
    }
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <v-card tag="section" class="inquiry pa-4 pa-sm-6 mt-8" rounded="lg" variant="flat" border aria-labelledby="inquiry-title">
    <h2 id="inquiry-title" class="text-h6 font-weight-bold mb-4">{{ title }}</h2>

    <v-alert v-if="sent" type="success" variant="tonal" role="status">
      Спасибо! Менеджер свяжется с вами.
    </v-alert>

    <form v-else class="ym-hide-content" method="post" novalidate @submit.prevent="submit">
      <v-defaults-provider :defaults="{ VTextField: { variant: 'outlined', density: 'comfortable' }, VTextarea: { variant: 'outlined', density: 'comfortable' } }">
        <v-row dense>
          <v-col cols="12" sm="6">
            <v-text-field v-model="form.name" label="Имя" name="name" autocomplete="name" maxlength="150" :error-messages="errors.name" />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field v-model="form.phone" label="Телефон" name="phone" type="tel" autocomplete="tel" maxlength="32" :error-messages="errors.phone" />
          </v-col>
          <v-col cols="12" sm="6">
            <v-text-field v-model="form.email" label="E-mail" name="email" type="email" autocomplete="email" maxlength="254" :error-messages="errors.email" />
          </v-col>
          <template v-if="wholesale">
            <v-col cols="12" sm="6">
              <v-text-field v-model="form.company" label="Компания" name="company" autocomplete="organization" maxlength="255" :error-messages="errors.company" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field v-model="form.city" label="Город" name="city" autocomplete="address-level2" maxlength="150" :error-messages="errors.city" />
            </v-col>
          </template>
          <v-col cols="12">
            <v-textarea
              v-model="form.message"
              :label="wholesale ? 'Что вас интересует' : 'Сообщение'"
              name="message"
              rows="4"
              auto-grow
              maxlength="5000"
              :error-messages="errors.message"
            />
          </v-col>
        </v-row>
      </v-defaults-provider>

      <!-- Ловушка для ботов: люди это поле не видят. -->
      <div class="inquiry-trap" aria-hidden="true">
        <label>Сайт <input v-model="website" type="text" name="website" tabindex="-1" autocomplete="off"></label>
      </div>

      <v-checkbox v-model="consent" density="compact" hide-details="auto" :error-messages="errors.personal_data_consent">
        <template #label>
          <span>Согласен на обработку персональных данных по <NuxtLink to="/policy/" target="_blank" @click.stop>политике конфиденциальности</NuxtLink></span>
        </template>
      </v-checkbox>

      <v-alert v-if="errors.form" type="error" variant="tonal" class="my-3" role="alert">{{ errors.form }}</v-alert>
      <v-btn type="submit" color="primary" class="mt-3" :loading="pending">Отправить</v-btn>
    </form>
  </v-card>
</template>

<style scoped>
.inquiry-trap {
  position: absolute;
  left: -10000px;
  width: 1px;
  height: 1px;
  overflow: hidden;
}
</style>
