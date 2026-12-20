-- первый CTE считает выручку по дням, WITH даёт промежуточному результату имя
WITH daily AS (
    -- приводим время оплаты к UTC и оставляем дату
    SELECT (p.paid_at AT TIME ZONE 'UTC')::date AS day,
           -- выручка это сумма количества умноженного на цену покупки
           sum(i.quantity * i.unit_price) AS revenue
    -- в отчёт попадают оплаченные позиции
    FROM payments p JOIN order_items i ON i.order_id = p.order_id
    -- берём оплаты от начала первого дня до начала дня после последней даты
    WHERE p.paid_at >= (CAST(:start_date AS date)::timestamp AT TIME ZONE 'UTC')
      AND p.paid_at < ((CAST(:end_date AS date) + 1)::timestamp AT TIME ZONE 'UTC')
    -- группируем по первому полю SELECT, по дате
    GROUP BY 1
-- второй CTE создаёт список всех дней выбранного периода
), calendar AS (
    SELECT CAST(:start_date AS date) + n AS day
    -- generate_series выдаёт номера дней, начиная с нуля
    FROM generate_series(0, CAST(:end_date AS date) - CAST(:start_date AS date)) n
-- третий CTE соединяет календарь с выручкой, дни без продаж получают 0
), complete AS (
    SELECT c.day, coalesce(d.revenue, 0) AS revenue FROM calendar c LEFT JOIN daily d USING (day)
)
-- LAG берёт выручку предыдущего дня, считаем разницу с ней
SELECT day, revenue, revenue - lag(revenue) OVER (ORDER BY day) AS change,
       -- оконный SUM считает накопительную выручку от начала периода
       sum(revenue) OVER (ORDER BY day) AS running_revenue
-- сортируем по дате и выдаём страницу уже рассчитанного отчёта
FROM complete ORDER BY day LIMIT :limit OFFSET :offset
