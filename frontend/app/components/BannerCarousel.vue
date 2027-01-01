<script setup lang="ts">
import type { components } from '~/types/api'

type Banner = components['schemas']['Banner']
type BannerSlide = Banner & {
  buttonLabel?: string
  // offset — сдвиг фото вверх на узком экране, cut — сколько срезано снизу на широком,
  // zoom — ширина фото на широком экране: на исходнике сверху надпись, снизу звёзды, их не показываем.
  photo?: { width: number; height: number; offset: string; cut: string; zoom?: string }
}

// heading — заголовок страницы (H1): плашка над текстом каждого баннера.
const props = defineProps<{ banners: Banner[]; heading: string }>()

const defaultSlides: BannerSlide[] = [
  {
    title: 'Защита салона автомобиля',
    subtitle: 'Готовые лекала для экранов, приборных панелей и глянцевых деталей салона.',
    link: '/catalog/gotovye-lekala-dlya-okleyki/lekala-dlya-salona-avtomobilya/',
    image: '/interior-banner.webp',
    buttonLabel: 'Выбрать комплект',
    photo: { width: 900, height: 1200, offset: '-44%', cut: '26%', zoom: '850px' },
  },
  {
    title: 'Защита кузова автомобиля',
    subtitle: 'Готовые лекала для кузова, фар и порогов. Плёнка защищает от сколов и царапин.',
    link: '/catalog/gotovye-lekala-dlya-okleyki/',
    image: '/paint-protection-banner.webp',
    buttonLabel: 'Смотреть лекала',
    photo: { width: 1275, height: 1589, offset: '-42%', cut: '26%' },
  },
  {
    title: 'Защитные стёкла для экранов',
    subtitle: 'Прозрачные стёкла для дисплеев мультимедиа, приборных панелей и климат-контроля.',
    link: '/catalog/zashchitnoe-steklo-ekranov-multimedia-pribornykh-paneley-klimat-kontrolya/',
    image: '/screen-glass-banner.webp',
    buttonLabel: 'Выбрать стекло',
    photo: { width: 900, height: 1200, offset: '-42%', cut: '28%' },
  },
]

const slides = computed<BannerSlide[]>(() => props.banners.length ? props.banners : defaultSlides)
const activeSlide = ref(0)
</script>

<template>
  <section class="home-banner" aria-label="Баннеры магазина">
    <v-carousel
      v-model="activeSlide"
      height="auto"
      :show-arrows="false"
      :hide-delimiters="slides.length === 1"
      hide-delimiter-background
    >
      <v-carousel-item v-for="(banner, index) in slides" :key="index" :value="index">
        <div
          class="banner-slide"
          :class="{
            'banner-slide--image': banner.image && !banner.photo,
            'banner-slide--photo': banner.photo,
            'banner-slide--controls': slides.length > 1,
          }"
          :style="banner.image && !banner.photo ? { '--banner-image': 'url(' + JSON.stringify(banner.image) + ')' } : undefined"
        >
          <div class="banner-copy">
            <component :is="index === 0 ? 'h1' : 'p'" class="banner-eyebrow">
              <v-icon icon="mdi-content-cut" size="16" aria-hidden="true" />
              {{ heading }}
            </component>
            <p class="banner-title">{{ banner.title }}</p>
            <p v-if="banner.subtitle" class="banner-subtitle">{{ banner.subtitle }}</p>
            <NuxtLink :to="banner.link || '/cars/'" class="banner-link">
              {{ banner.buttonLabel || (banner.link && banner.link !== '/cars/' ? 'Подробнее' : 'Подобрать по авто') }}
            </NuxtLink>
          </div>
          <div v-if="banner.photo && banner.image" class="banner-photo">
            <img
              :src="banner.image"
              :width="banner.photo.width"
              :height="banner.photo.height"
              :style="{ '--banner-photo-offset': banner.photo.offset, '--banner-photo-cut': banner.photo.cut, '--banner-photo-zoom': banner.photo.zoom }"
              :fetchpriority="index === 0 ? 'high' : undefined"
              :loading="index === 0 ? 'eager' : 'lazy'"
              :decoding="index === 0 ? 'sync' : 'async'"
              alt=""
            >
          </div>
        </div>
      </v-carousel-item>

      <template #item="{ props: buttonProps, item }">
        <button
          v-bind="buttonProps"
          type="button"
          class="banner-dot"
          :aria-label="typeof item.value === 'number' ? slides[item.value]?.title : undefined"
          :aria-pressed="item.value === activeSlide"
        />
      </template>
    </v-carousel>

  </section>
</template>

<style scoped>
.home-banner {
  overflow: hidden;
  border-radius: 16px;
}

.banner-slide {
  position: relative;
  display: flex;
  align-items: center;
  min-height: 300px;
  padding: 28px clamp(20px, 4vw, 48px);
  background: linear-gradient(110deg, #1b2a5e 0%, #365edc 55%, #7aa0ff 100%);
  color: #fff;
}

.banner-slide--image {
  background-image: linear-gradient(100deg, #101832ed 0%, #101832b8 60%, #10183230 100%), var(--banner-image);
  background-position: center;
  background-size: cover;
}

.banner-slide--controls {
  padding-bottom: 54px;
}

.banner-copy {
  position: relative;
  z-index: 1;
  max-width: 35rem;
  overflow-wrap: anywhere;
}

.banner-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
  padding: 6px 14px 6px 10px;
  border: 1px solid #ffffff3d;
  border-radius: 20px;
  background: #365edc;
  color: #fff;
  font-size: 0.8125rem;
  font-weight: 700;
  line-height: 1.3;
}

.banner-title {
  max-width: 32rem;
  margin-bottom: 12px;
  font-size: clamp(1.625rem, 3.2vw, 2.25rem);
  font-weight: 800;
  line-height: 1.18;
}

.banner-subtitle {
  max-width: 29rem;
  margin-bottom: 20px;
  color: #f0f3ff;
  font-size: 0.875rem;
  line-height: 1.55;
}

.banner-link {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  padding: 10px 20px;
  border-radius: 10px;
  background: #fff;
  color: #2747b3;
  font-size: 0.875rem;
  font-weight: 700;
  text-decoration: none;
}

.banner-link:hover {
  background: #e9efff;
}

.banner-link:focus-visible,
.banner-dot:focus-visible {
  outline: 2px solid #fff;
  outline-offset: 3px;
}

.banner-slide.banner-slide--photo {
  background: #101832;
}

.banner-slide--photo .banner-copy {
  max-width: 46%;
}

.banner-photo {
  position: absolute;
  inset: 0 0 0 40%;
  overflow: hidden;
  mask-image: linear-gradient(to right, transparent, #000 29%);
}

.banner-photo img {
  position: absolute;
  right: 0;
  bottom: 0;
  display: block;
  width: max(100%, var(--banner-photo-zoom, 750px));
  height: auto;
  transform: translateY(var(--banner-photo-cut));
}

.home-banner :deep(.v-carousel__controls) {
  justify-content: flex-start;
  gap: 6px;
  overflow-x: auto;
  padding-inline: clamp(20px, 4vw, 48px);
}

.banner-dot {
  width: 26px;
  min-width: 26px;
  min-height: 36px;
  margin: 0;
  border-radius: 4px;
  cursor: pointer;
}

.banner-dot::before {
  display: block;
  height: 4px;
  border-radius: 2px;
  background: #ffffff80;
  content: '';
}

.banner-dot[aria-pressed='true']::before {
  background: #fff;
}

@media (max-width: 850px) {
  .banner-slide.banner-slide--photo {
    display: block;
    min-height: 0;
    padding: 28px 0 0;
  }

  .banner-slide--photo .banner-copy {
    max-width: 35rem;
    padding-inline: clamp(20px, 4vw, 48px);
  }

  .banner-photo {
    position: relative;
    inset: auto;
    aspect-ratio: 5 / 2;
    margin-top: 16px;
    mask-image: linear-gradient(transparent, #000 22% 74%, #0008);
  }

  .banner-photo img {
    position: static;
    width: 100%;
    transform: translateY(var(--banner-photo-offset));
  }
}

@media (max-width: 600px) {
  .banner-eyebrow {
    gap: 6px;
    padding: 5px 10px 5px 8px;
    font-size: clamp(0.6875rem, 3.1vw, 0.75rem);
  }

  .banner-slide {
    background-image: linear-gradient(110deg, #1b2a5e 0%, #365edc 70%, #466dcf 100%);
  }

  .banner-slide--image {
    background-image: linear-gradient(#101832cd, #101832cd), var(--banner-image);
  }
}
</style>
