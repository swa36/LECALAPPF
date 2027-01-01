import { imageSrcset, imageVariant, type ImagePreset } from '~/utils/imageVariant'

/**
 * Уменьшенные копии фото для витрины. Если копия не загрузилась (imgproxy недоступен),
 * `retry` переключает это фото на оригинал и возвращает true; false — оригинал тоже не загрузился.
 */
export function useImageVariants() {
  const proxy = String(useRuntimeConfig().public.imageProxy ?? '')
  const originals = ref(new Set<string>())

  function src(url: string, preset: ImagePreset): string {
    return originals.value.has(url) ? url : imageVariant(url, preset, proxy)
  }

  function srcset(url: string): string | undefined {
    return originals.value.has(url) ? undefined : imageSrcset(url, proxy)
  }

  function retry(url: string, preset: ImagePreset): boolean {
    if (src(url, preset) === url) return false
    originals.value.add(url)
    return true
  }

  return { src, srcset, retry }
}
