import { PAYMENT_GOAL, paymentGoalParams, type GoalParams } from '~/utils/metrika'

/**
 * Цель Метрики «оплата прошла» (payment_success) с номером заказа и суммой.
 * Вызывать в setup: функцию цели плагин Метрики отдаёт сразу, после await контекста Nuxt уже может не быть.
 * Без счётчика (и на сервере) ничего не делает. На /pay/ счётчик не подключён — цель уйдёт на следующей
 * странице без секрета, поэтому после оплаты по ссылке покупатель переходит на /checkout/result/.
 */
export function usePaymentGoal() {
  const goal = useNuxtApp().$metrikaGoal as ((name: string, params: GoalParams) => void) | undefined
  return (orderNumber: string, amount: number) => {
    try {
      goal?.(PAYMENT_GOAL, paymentGoalParams(orderNumber, amount))
    }
    catch {
      // Метрика не должна ломать оплату.
    }
  }
}
