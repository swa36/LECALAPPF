/** ИНН: 10 цифр у организации, 12 у ИП, плюс контрольные цифры ФНС — как shop/inn.py на сервере. */

export type InnKind = 'organization' | 'entrepreneur'
export type InnCheck = { ok: true, kind: InnKind } | { ok: false, error: string }

export const INN_REQUIRED = 'Укажите ИНН организации или ИП.'
export const INN_CHECKSUM_ERROR = 'Такого ИНН нет: не сходится контрольная цифра. Проверьте номер.'

const WEIGHTS_10 = [2, 4, 10, 3, 5, 9, 4, 6, 8]
const WEIGHTS_11 = [7, 2, 4, 10, 3, 5, 9, 4, 6, 8]
const WEIGHTS_12 = [3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8]

function checkDigit(digits: number[], weights: number[]) {
  return weights.reduce((sum, weight, index) => sum + weight * digits[index]!, 0) % 11 % 10
}

/** Только цифры, не больше 12: так поле ИНН чистит ввод и вставку. */
export function innDigits(value: string): string {
  return value.replace(/\D/g, '').slice(0, 12)
}

export function checkInn(value: string): InnCheck {
  const inn = value.trim()
  if (!inn) return { ok: false, error: INN_REQUIRED }
  if (!/^\d+$/.test(inn) || (inn.length !== 10 && inn.length !== 12)) {
    return { ok: false, error: `В ИНН 10 цифр у организации или 12 у ИП, сейчас ${inn.replace(/\D/g, '').length}.` }
  }
  const digits = [...inn].map(Number)
  const valid = inn.length === 10
    ? checkDigit(digits, WEIGHTS_10) === digits[9]
    : checkDigit(digits, WEIGHTS_11) === digits[10] && checkDigit(digits, WEIGHTS_12) === digits[11]
  if (!valid) return { ok: false, error: INN_CHECKSUM_ERROR }
  return { ok: true, kind: inn.length === 10 ? 'organization' : 'entrepreneur' }
}

export const INN_KIND_LABEL: Record<InnKind, string> = {
  organization: 'ИНН организации',
  entrepreneur: 'ИНН индивидуального предпринимателя',
}
