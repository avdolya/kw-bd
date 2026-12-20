-- отчёт показывает физический и доступный остаток товара на каждом складе
SELECT p.id AS product_id, p.name, w.id AS warehouse_id,
       -- если строки остатка нет, COALESCE подставляет 0 вместо NULL
       coalesce(s.quantity, 0) AS quantity, coalesce(s.available, 0) AS available
-- CROSS JOIN строит все пары товар и склад
FROM products p CROSS JOIN warehouses w
-- подтягиваем остатки, пары без остатка тоже остаются в результате
LEFT JOIN v_available_stock s ON s.product_id = p.id AND s.warehouse_id = w.id
-- оставляем товары выбранной категории
WHERE p.category_id = :ref_id
-- сортировка по товару и складу, LIMIT и OFFSET задают страницу
ORDER BY p.id, w.id LIMIT :limit OFFSET :offset
