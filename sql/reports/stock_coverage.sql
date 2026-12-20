-- первый CTE считает число проданных единиц по каждому товару и складу
WITH sales AS (
    SELECT o.warehouse_id, i.product_id, sum(i.quantity) AS units
    -- через оплаты, заказы и позиции берём оплаченные товары
    FROM payments p JOIN orders o ON o.id = p.order_id
    JOIN order_items i ON i.order_id = o.id
    -- ограничиваем оплаты выбранным периодом в UTC
    WHERE p.paid_at >= (CAST(:start_date AS date)::timestamp AT TIME ZONE 'UTC')
      AND p.paid_at < ((CAST(:end_date AS date) + 1)::timestamp AT TIME ZONE 'UTC')
    -- группируем продажи отдельно по каждой паре склад и товар
    GROUP BY o.warehouse_id, i.product_id
-- второй CTE считает, на сколько дней хватит доступного остатка
), coverage AS (
    SELECT s.warehouse_id, s.product_id, s.available,
           -- доступный остаток умножаем на число дней периода и делим на объём продаж
           round(s.available::numeric * (CAST(:end_date AS date) - CAST(:start_date AS date) + 1)
                 -- NULLIF защищает от деления на ноль, при отсутствии продаж оценка NULL
                 / nullif(d.units, 0), 2) AS days_remaining
    -- LEFT JOIN сохраняет остатки товаров, даже если продаж не было
    FROM v_available_stock s LEFT JOIN sales d USING (warehouse_id, product_id)
)
-- RANK задаёт приоритет внутри каждого склада, меньший запас в днях идёт первым
SELECT *, rank() OVER (PARTITION BY warehouse_id ORDER BY days_remaining NULLS LAST) AS urgency
-- сортируем по складу, приоритету и товару, затем пагинация
FROM coverage ORDER BY warehouse_id, urgency, product_id LIMIT :limit OFFSET :offset
