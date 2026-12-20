-- отчёт о количестве и стоимости принятых поставок каждого поставщика
SELECT supplier.id, supplier.name, count(DISTINCT s.id) AS receipts,
       -- суммируем количество и закупочную стоимость позиций
       sum(i.quantity) AS units, sum(i.quantity * i.unit_price) AS cost
-- берём заголовки накладных
FROM supplies s
-- подтягиваем поставщика
JOIN suppliers supplier ON supplier.id = s.supplier_id
-- соединяем с позициями накладной, COUNT DISTINCT считает накладную один раз
JOIN supply_items i ON i.supply_id = s.id
-- оставляем только принятые накладные за указанный период
WHERE s.status = 'received' AND s.supply_date BETWEEN :start_date AND :end_date
-- группируем по поставщикам, HAVING проверяет сумму уже после группировки (при положительных количествах условие всегда выполняется)
GROUP BY supplier.id HAVING sum(i.quantity) > 0
-- сначала поставщики с наибольшей стоимостью поступлений, затем пагинация
ORDER BY cost DESC, supplier.id LIMIT :limit OFFSET :offset
