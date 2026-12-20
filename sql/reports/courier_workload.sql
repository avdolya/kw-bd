-- отчёт о нагрузке курьеров, считаем все назначенные доставки
SELECT u.id, u.email, count(d.order_id) AS assigned_orders,
       -- FILTER считает только те доставки, которые уже выданы, но ещё не вручены
       count(*) FILTER (WHERE d.handed_at IS NOT NULL AND d.delivered_at IS NULL) AS in_transit,
       -- отдельно считаем вручённые за выбранный период
       count(*) FILTER (
           WHERE (d.delivered_at AT TIME ZONE 'UTC')::date BETWEEN :start_date AND :end_date
       ) AS delivered_in_period
-- берём пользователей и через таблицы связей оставляем роль courier
FROM users u
JOIN user_roles ur ON ur.user_id = u.id
JOIN roles r ON r.id = ur.role_id AND r.code = 'courier'
-- LEFT JOIN сохраняет курьеров, у которых ещё нет доставок
LEFT JOIN deliveries d ON d.courier_id = u.id
-- группируем по каждому курьеру, сначала показываем самых загруженных
GROUP BY u.id ORDER BY assigned_orders DESC, u.id LIMIT :limit OFFSET :offset
