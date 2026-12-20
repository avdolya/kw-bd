-- история заказов покупателя, включая сумму, склад и время оплаты
SELECT summary.order_id, summary.status, summary.created_at, summary.total,
       u.email, w.name AS warehouse, p.paid_at
-- сумму заказа уже считает обычное представление
FROM v_order_summary summary
-- подтягиваем email покупателя
JOIN users u ON u.id = summary.customer_id
-- подтягиваем название склада
JOIN warehouses w ON w.id = summary.warehouse_id
-- LEFT JOIN оставляет неоплаченные заказы, paid_at будет NULL
LEFT JOIN payments p ON p.order_id = summary.order_id
-- фильтруем по ID покупателя
WHERE summary.customer_id = :ref_id
-- сначала свежие заказы, ID задаёт порядок при одинаковой дате
ORDER BY summary.created_at DESC, summary.order_id DESC LIMIT :limit OFFSET :offset
