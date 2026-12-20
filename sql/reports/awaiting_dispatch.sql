-- отчёт показывает оплаченные заказы, которые долго ждут выдачи
SELECT o.id, o.warehouse_id, p.paid_at,
       -- EXISTS проверяет, создана ли запись доставки, возвращает true или false
       EXISTS (SELECT 1 FROM deliveries d WHERE d.order_id = o.id) AS courier_assigned
-- соединяем заказ с оплатой, чтобы узнать время платежа
FROM orders o JOIN payments p ON p.order_id = o.id
-- оставляем заказы со статусом paid и оплатой раньше заданного числа часов
WHERE o.status = 'paid' AND p.paid_at < now() - make_interval(hours => :hours)
-- сначала показываем самые давно оплаченные, затем пагинация
ORDER BY p.paid_at, o.id LIMIT :limit OFFSET :offset
