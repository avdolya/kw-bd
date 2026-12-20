-- обычное представление для доступных остатков, вычисляется при чтении
CREATE VIEW v_available_stock AS
-- доступно для заказа = физическое количество минус резерв
SELECT warehouse_id, product_id, quantity, reserved, quantity - reserved AS available FROM stock;

-- представление со сводкой заказов и рассчитанной общей суммой
CREATE VIEW v_order_summary AS
SELECT o.id AS order_id, o.customer_id, o.warehouse_id, o.status, o.created_at,
       -- COALESCE возвращает 0, если у заказа пока нет суммы
       coalesce(lines.total, 0) AS total
FROM orders o
-- LATERAL позволяет для каждого заказа отдельно посчитать сумму его позиций
LEFT JOIN LATERAL (
    -- складываем количество умноженное на цену на момент оформления
    SELECT sum(i.quantity * i.unit_price) AS total FROM order_items i WHERE i.order_id = o.id
-- LEFT JOIN сохраняет заказ даже при отсутствии позиций
) lines ON true;

-- материализованное представление хранит готовый снимок продаж по дням
CREATE MATERIALIZED VIEW mv_daily_sales AS
-- переводим время оплаты в UTC и берём дату без времени
SELECT (p.paid_at AT TIME ZONE 'UTC')::date AS day,
       -- считаем число уникальных оплаченных заказов и сумму выручки
       count(DISTINCT p.order_id) AS order_count, sum(i.quantity * i.unit_price) AS revenue
FROM payments p JOIN order_items i ON i.order_id = p.order_id
-- GROUP BY 1 группирует по первому выражению SELECT, то есть по дате
GROUP BY 1;

-- функция обновляет сохранённый снимок, SECURITY DEFINER даёт права владельца функции
CREATE FUNCTION refresh_daily_sales() RETURNS void LANGUAGE sql SECURITY DEFINER
-- фиксируем порядок поиска объектов внутри функции с повышенными правами
SET search_path = pg_catalog, public, pg_temp
-- REFRESH выполняет запрос заново и заменяет сохранённые результаты
AS $$ REFRESH MATERIALIZED VIEW public.mv_daily_sales $$;
-- убираем доступ к вызову у всех по умолчанию, нужной роли выдаём его отдельно
REVOKE EXECUTE ON FUNCTION refresh_daily_sales() FROM PUBLIC;
