-- отчёт показывает товары без оплаченных продаж за период
SELECT p.id, p.sku, p.name
FROM products p
-- оставляем товар, только если связанного оплаченного заказа за период нет
WHERE NOT EXISTS (
    -- EXISTS проверяет наличие строки, конкретное значение SELECT 1 роли не играет
    SELECT 1 FROM order_items i JOIN payments pay ON pay.order_id = i.order_id
    -- сопоставляем позиции именно с текущим товаром внешнего запроса
    WHERE i.product_id = p.id
      -- ограничиваем время оплаты от начала первого дня до конца последнего дня периода
      AND pay.paid_at >= (CAST(:start_date AS date)::timestamp AT TIME ZONE 'UTC')
      AND pay.paid_at < ((CAST(:end_date AS date) + 1)::timestamp AT TIME ZONE 'UTC')
)
-- сортируем по ID и выдаём страницу
ORDER BY p.id LIMIT :limit OFFSET :offset
