/** Маска телефона для России, Казахстана и Беларуси: +7 (900) 123-45-67, +375 (29) 123-45-67. */

export type PhoneCountry = 'RU' | 'KZ' | 'BY'

type PhoneSpec = {
  code: PhoneCountry
  name: string
  dial: string
  /** Группы цифр номера без кода страны: (900) 123-45-67 → [3, 3, 2, 2]. */
  groups: number[]
}

export const PHONE_COUNTRIES: PhoneSpec[] = [
  { code: 'RU', name: 'Россия', dial: '7', groups: [3, 3, 2, 2] },
  { code: 'KZ', name: 'Казахстан', dial: '7', groups: [3, 3, 2, 2] },
  { code: 'BY', name: 'Беларусь', dial: '375', groups: [2, 3, 2, 2] },
]

export function phoneSpec(country: PhoneCountry): PhoneSpec {
  return PHONE_COUNTRIES.find(item => item.code === country) ?? PHONE_COUNTRIES[0]!
}

function nationalLength(spec: PhoneSpec) {
  return spec.groups.reduce((sum, size) => sum + size, 0)
}

/** Код страны в начале номера с «+»: '7', '375' или undefined. */
export function phoneDial(value: string): string | undefined {
  const trimmed = value.trim()
  if (!trimmed.startsWith('+')) return undefined
  const digits = trimmed.replace(/\D/g, '')
  if (digits.startsWith('375')) return '375'
  if (digits.startsWith('7')) return '7'
  return undefined
}

/** Страна по номеру с «+»: у Казахстана после +7 идут 6 или 7, у России — остальные цифры. */
export function detectPhoneCountry(value: string): PhoneCountry | undefined {
  const dial = phoneDial(value)
  if (dial === '375') return 'BY'
  if (dial !== '7') return undefined
  const digits = value.replace(/\D/g, '')
  if (digits.length < 2) return undefined
  return /^7[67]/.test(digits) ? 'KZ' : 'RU'
}

/**
 * Цифры номера без кода страны; понимает +7…, 8…, +375…, 80… и номер без кода.
 * Первая «8» (у России и первая «7») — выход на межгород, а не цифра номера: так номер набирают
 * по одной цифре, начиная с 8. У Беларуси номер не начинается с 8 и 0 — их тоже отбрасываем.
 */
export function nationalDigits(country: PhoneCountry, value: string): string {
  const spec = phoneSpec(country)
  const trimmed = value.trim()
  const international = trimmed.startsWith('+')
  const length = nationalLength(spec)
  let digits = trimmed.replace(/\D/g, '')
  if ((international || digits.length > length) && digits.startsWith(spec.dial)) {
    digits = digits.slice(spec.dial.length)
  } else if (!international) {
    if (spec.dial === '7' && digits.startsWith('8')) digits = digits.slice(1)
    else if (spec.code === 'RU' && digits.startsWith('7')) digits = digits.slice(1)
    else if (spec.code === 'BY' && digits.startsWith('8')) digits = digits.slice(digits.startsWith('80') ? 2 : 1)
  }
  if (spec.code === 'BY') digits = digits.replace(/^0+/, '')
  return digits.slice(0, length)
}

/** Номер по маске страны; хвостовые скобки и дефисы не добавляем, чтобы Backspace стирал цифры. */
export function formatNationalPhone(country: PhoneCountry, national: string): string {
  const spec = phoneSpec(country)
  const parts: string[] = []
  let index = 0
  for (const size of spec.groups) {
    if (index >= national.length) break
    parts.push(national.slice(index, index + size))
    index += size
  }
  let result = `+${spec.dial}`
  if (!parts.length) return result
  result += ` (${parts[0]}`
  if (parts.length > 1) result += `) ${parts[1]}`
  for (const part of parts.slice(2)) result += `-${part}`
  return result
}

export function formatPhone(country: PhoneCountry, value: string): string {
  const trimmed = value.trim()
  if (!trimmed || trimmed === '+') return trimmed
  const digits = trimmed.replace(/\D/g, '')
  // Одна «8» без «+» — выход на межгород; страну подскажет следующая цифра (80 — Беларусь, 87 — Казахстан).
  if (!trimmed.startsWith('+') && digits === '8') return '8'
  // «+3», «+37» — код страны ещё набирают, это не цифры номера.
  if (trimmed.startsWith('+') && PHONE_COUNTRIES.some(spec => spec.dial.length > digits.length && spec.dial.startsWith(digits))) {
    return `+${digits}`
  }
  const national = nationalDigits(country, trimmed)
  if (!national) return /\d/.test(trimmed) ? `+${phoneSpec(country).dial}` : ''
  return formatNationalPhone(country, national)
}

/**
 * Страна для набранного с «+» номера: код +375 — Беларусь, +7 — Россия или Казахстан по первой цифре номера.
 * Номер без «+» и недонабранный код страну не меняют.
 */
export function phoneCountryFor(current: PhoneCountry, value: string): PhoneCountry {
  const trimmed = value.trim()
  if (!trimmed.startsWith('+')) {
    // Номер с выходом на межгород: 80 — Беларусь, 86/87 — Казахстан, другие цифры — Россия.
    const local = trimmed.replace(/\D/g, '')
    if (!/^8\d/.test(local) || /^8[67]/.test(local) && current === 'KZ') return current
    return local.startsWith('80') ? 'BY' : /^8[67]/.test(local) ? 'KZ' : 'RU'
  }
  const dial = phoneDial(value)
  if (!dial) return current
  const detected = detectPhoneCountry(value)
  if (detected) return detected
  return dial === phoneSpec(current).dial ? current : dial === '375' ? 'BY' : 'RU'
}

export function phonePlaceholder(country: PhoneCountry): string {
  return country === 'BY' ? '+375 (29) 123-45-67' : '+7 (900) 123-45-67'
}

/** Номер для сервера (+79001234567, +375291234567) или '' для неполного или непонятного ввода. */
export function normalizePhone(value: string): string {
  const compact = value.replace(/[\s()-]/g, '')
  if (!/^\+?\d+$/.test(compact)) return ''
  if (/^\+7\d{10}$/.test(compact) || /^\+375\d{9}$/.test(compact)) return compact
  const digits = compact.replace('+', '')
  if (compact.startsWith('+')) return ''
  if (digits.length === 11 && (digits.startsWith('7') || digits.startsWith('8'))) return `+7${digits.slice(1)}`
  if (digits.length === 10 && digits.startsWith('9')) return `+7${digits}`
  if (digits.length === 12 && digits.startsWith('375')) return `+${digits}`
  return ''
}

export const PHONE_ERROR = 'Укажите телефон полностью: +7 (900) 123-45-67 или +375 (29) 123-45-67.'
