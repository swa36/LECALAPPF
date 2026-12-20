<script setup lang="ts">
// Полоса согласия на обработку персональных данных — как в VDF. Имя файла и классы без «cookie»
// и «consent» нарочно: по ним блокировщики рекламы режут стили, и полоса вылезает голым текстом.
import { staticPagePath } from '~/utils/staticPages'

const AGREEMENT_KEY = 'privacy_accepted'
const AGREEMENT_DAYS = 365
// Пока полоса видна, подвал получает отступ снизу: она не закрывает его последние строки.
const BAR_HEIGHT_VAR = '--pdn-bar-height'

const visible = ref(false)
const bar = useTemplateRef<HTMLElement>('bar')
let barObserver: ResizeObserver | null = null

function accepted(): boolean {
  try {
    if (localStorage.getItem(AGREEMENT_KEY)) return true
  } catch {
    // Хранилище может быть запрещено — проверяем cookie.
  }
  return document.cookie.split(';').some(part => part.trim().startsWith(`${AGREEMENT_KEY}=`))
}

function remember() {
  try {
    localStorage.setItem(AGREEMENT_KEY, 'yes')
  } catch {
    // Остаётся cookie.
  }
  const expires = new Date(Date.now() + AGREEMENT_DAYS * 24 * 60 * 60 * 1000).toUTCString()
  document.cookie = `${AGREEMENT_KEY}=yes; expires=${expires}; path=/; SameSite=Lax`
}

function publishHeight() {
  document.documentElement.style.setProperty(BAR_HEIGHT_VAR, `${bar.value?.offsetHeight ?? 0}px`)
}

watch(visible, async (isVisible) => {
  barObserver?.disconnect()
  barObserver = null
  if (!isVisible) {
    document.documentElement.style.removeProperty(BAR_HEIGHT_VAR)
    return
  }
  await nextTick()
  publishHeight()
  if (bar.value && typeof ResizeObserver !== 'undefined') {
    barObserver = new ResizeObserver(publishHeight)
    barObserver.observe(bar.value)
  }
})

let showTimer: ReturnType<typeof setTimeout> | undefined
onMounted(() => {
  if (!accepted()) showTimer = setTimeout(() => { visible.value = true }, 600)
})

onBeforeUnmount(() => {
  clearTimeout(showTimer)
  barObserver?.disconnect()
  document.documentElement.style.removeProperty(BAR_HEIGHT_VAR)
})

function accept() {
  remember()
  visible.value = false
}
</script>

<template>
  <Transition name="pdn-slide">
    <section v-if="visible" ref="bar" class="pdn-bar" aria-labelledby="pdn-bar-title">
      <div class="pdn-inner">
        <v-icon class="pdn-icon" icon="mdi-shield-lock-outline" size="24" aria-hidden="true" />
        <div class="pdn-content">
          <h2 id="pdn-bar-title" class="pdn-title">Согласие на обработку персональных данных</h2>
          <p class="pdn-text">
            В соответствии с Федеральным законом от 27.07.2006 <strong>№&nbsp;152-ФЗ «О персональных данных»</strong>
            мы обязаны получить ваше согласие. Мы используем <strong>файлы cookie</strong> для работы сайта
            и аналитики (Яндекс Метрика). Продолжая пользоваться сайтом, вы соглашаетесь
            с&nbsp;<NuxtLink :to="staticPagePath('policy')" class="pdn-link">политикой конфиденциальности</NuxtLink>.
          </p>
        </div>
        <v-btn class="pdn-button" color="primary" variant="flat" size="large" @click="accept">Согласен</v-btn>
      </div>
    </section>
  </Transition>
</template>

<style scoped>
/* Полоса снизу, а не окно на весь экран: не закрывает содержимое страницы. */
.pdn-bar {
  position: fixed;
  inset-inline: 0;
  bottom: 0;
  z-index: 1200;
  padding-bottom: env(safe-area-inset-bottom);
  border-top: 3px solid rgb(var(--v-theme-primary));
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  box-shadow: 0 -8px 28px rgb(0 0 0 / 0.25);
}

.pdn-inner {
  display: flex;
  align-items: center;
  gap: 16px;
  max-width: 1200px;
  margin-inline: auto;
  padding: 14px 20px;
}

.pdn-icon {
  flex-shrink: 0;
  color: rgb(var(--v-theme-primary));
}

.pdn-content {
  flex: 1;
  min-width: 0;
}

.pdn-title {
  margin: 0 0 4px;
  font-size: 0.875rem;
  font-weight: 700;
  line-height: 1.3;
}

.pdn-text {
  margin: 0;
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
  line-height: 1.55;
}

.pdn-text strong {
  color: rgb(var(--v-theme-on-surface));
  font-weight: 600;
}

.pdn-link {
  color: rgb(var(--v-theme-primary-darken));
  font-weight: 600;
  text-underline-offset: 2px;
}

.pdn-button {
  flex-shrink: 0;
  min-width: 160px;
}

/* Планшет и телефон: кнопка под текстом во всю ширину. */
@media (max-width: 900px) {
  .pdn-inner {
    flex-wrap: wrap;
    gap: 10px 14px;
    padding: 12px 16px;
  }

  .pdn-icon {
    align-self: flex-start;
    margin-top: 2px;
  }

  .pdn-content {
    flex: 1 1 240px;
  }

  .pdn-button {
    flex: 1 1 100%;
  }
}

@media (max-width: 600px) {
  .pdn-inner {
    padding: 12px 14px;
  }

  .pdn-text {
    font-size: 0.78rem;
    line-height: 1.5;
  }
}

.pdn-slide-enter-active {
  transition: opacity 0.3s ease, transform 0.3s cubic-bezier(0.22, 1, 0.36, 1);
}

.pdn-slide-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.pdn-slide-enter-from,
.pdn-slide-leave-to {
  opacity: 0;
  transform: translateY(100%);
}

@media (prefers-reduced-motion: reduce) {
  .pdn-slide-enter-active,
  .pdn-slide-leave-active {
    transition: opacity 0.2s ease;
  }

  .pdn-slide-enter-from,
  .pdn-slide-leave-to {
    transform: none;
  }
}
</style>
