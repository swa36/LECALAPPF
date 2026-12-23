import { ORDER_GOAL, PAYMENT_GOAL, orderGoalParams, type GoalParams } from '~/utils/metrika'

/**
 * Цель Метрики с номером заказа и суммой.
 * Вызывать в setup: функцию цели плагин Метрики отдаёт сразу, после await контекста Nuxt уже может не быть.
 * Без счётчика (и на сервере) ничего не делает. На /pay/ счётчик не подключён — цель уйдёт на следующей
 * странице без секрета, поэтому после оплаты по ссылке покупатель переходит на /checkout/result/.
 */
function useOrderGoal(name: string) {
  const goal = useNuxtApp().$metrikaGoal as ((name: string, params: GoalParams) => void) | undefined
  return (orderNumber: string, amount: number) => {
    try {
      goal?.(name, orderGoalParams(orderNumber, amount))
    }
    catch {
      // Метрика не должна ломать заказ и оплату.
    }
  }
}

/** «Оплата прошла» (payment_success). */
export const usePaymentGoal = () => useOrderGoal(PAYMENT_GOAL)

/** «Заказ создан» (order_created): и со счётом, и с оплатой картой. */
export const useOrderCreatedGoal = () => useOrderGoal(ORDER_GOAL)
