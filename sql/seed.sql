-- создаём учебную категорию, имя равно префиксу, который передаёт seed.py
INSERT INTO categories(name) VALUES (CAST(:prefix AS text));
-- создаём один учебный склад с тем же префиксом
INSERT INTO warehouses(name, address) VALUES (CAST(:prefix AS text), 'Москва, учебный склад');
-- создаём поставщика для этого набора
INSERT INTO suppliers(name, inn)
-- || склеивает строки, lpad дополняет ID категории нулями до 10 цифр
VALUES (CAST(:prefix AS text), '99' || lpad((SELECT id::text FROM categories WHERE name=CAST(:prefix AS text)), 10, '0'));

-- создаём 100 товаров, generate_series даёт номера от 1 до 100
INSERT INTO products(category_id, sku, name, price)
-- артикул собираем из префикса и номера, название выбираем из массива по кругу через остаток от деления
SELECT c.id, CAST(:prefix AS text) || '-' || n, (ARRAY['Чай', 'Кружка', 'Фильтр', 'Термос'])[1 + n % 4] || ' ' || n,
       -- цена зависит от номера, у первого товара цена 102.50
       100 + n * 2.50
-- для каждой цифры создаём товар именно в учебной категории
FROM categories c CROSS JOIN generate_series(1,100) n WHERE c.name=CAST(:prefix AS text);

-- для каждой пары учебный склад и товар создаём остаток в 100000 единиц
INSERT INTO stock(warehouse_id, product_id, quantity)
SELECT w.id, p.id, 100000 FROM warehouses w CROSS JOIN products p
JOIN categories c ON c.id=p.category_id WHERE w.name=CAST(:prefix AS text) AND c.name=CAST(:prefix AS text);

-- генерируем 200 вымышленных email, аккаунты неактивны и не предназначены для входа
INSERT INTO users(email, hashed_password, is_active, is_superuser, is_verified)
SELECT CAST(:prefix AS text) || '-' || n || '@example.com', '!', false, false, false FROM generate_series(1,200) n;

-- создаём профили из учебных пользователей, шаблон имени дополняем ID
INSERT INTO customers(user_id,full_name)
-- split_part берёт часть email до @, оператор ~ проверяет совпадение с шаблоном набора
SELECT id, 'Учебный покупатель ' || id FROM users WHERE split_part(email,'@',1) ~ :email_pattern;
-- создаём один учебный адрес для каждого профиля
INSERT INTO addresses(customer_id,address)
SELECT c.user_id, 'Москва, учебный адрес ' || c.user_id
FROM customers c JOIN users u ON u.id=c.user_id WHERE split_part(u.email,'@',1) ~ :email_pattern;

-- CTE нумерует учебные адреса через ROW_NUMBER, чтобы выбирать их по номеру
WITH buyers AS (
    SELECT a.id, a.customer_id, a.address, row_number() OVER (ORDER BY a.id) AS seq
    FROM addresses a JOIN users u ON u.id = a.customer_id WHERE split_part(u.email,'@',1) ~ :email_pattern
)
-- создаём столько заказов, сколько seed.py передаёт в параметре orders
INSERT INTO orders(customer_id,address_id,shipping_address,warehouse_id,status,created_at)
SELECT b.customer_id,b.id,b.address,w.id,
       -- распределяем статусы по кругу, paid встречается дважды в массиве
       (ARRAY['awaiting_payment','paid','paid','cancelled','delivered'])[1 + n % 5],
       -- задаём разные даты на основе номера заказа и остатка от деления на 365
       timestamptz '2026-01-01 10:00:00+00' + make_interval(days => n % 365)
-- generate_series создаёт строку на каждый заказ, формула выбирает покупателя из 200 профилей
FROM generate_series(1, :orders) n JOIN buyers b ON b.seq = 1 + (n % 199 + n / 199) % 200
JOIN warehouses w ON w.name = CAST(:prefix AS text);

-- нумеруем учебные товары от 1 до 100
WITH items AS (
    SELECT p.id, p.price, row_number() OVER (ORDER BY p.id) AS seq
    FROM products p JOIN categories c ON c.id = p.category_id WHERE c.name = CAST(:prefix AS text)
)
-- создаём для каждого заказа одну позицию с количеством от 1 до 4 и ценой товара
INSERT INTO order_items(order_id, product_id, quantity, unit_price)
SELECT o.id, p.id, 1 + o.id % 4, p.price
FROM orders o JOIN warehouses w ON w.id = o.warehouse_id AND w.name = CAST(:prefix AS text)
-- выбираем товар по номеру заказа, чтобы распределить позиции по каталогу
JOIN items p ON p.seq = 1 + o.id % 100;

-- фиксируем оплату через 15 минут после создания только у paid и delivered
INSERT INTO payments(order_id, paid_at)
SELECT o.id, o.created_at + interval '15 minutes' FROM orders o
JOIN warehouses w ON w.id = o.warehouse_id AND w.name = CAST(:prefix AS text)
WHERE o.status IN ('paid', 'delivered');

-- для доставленных заказов добавляем выдачу через час и вручение через три часа
INSERT INTO deliveries(order_id, courier_id, handed_at, delivered_at)
SELECT o.id, courier.id, o.created_at + interval '1 hour', o.created_at + interval '3 hours'
FROM orders o JOIN warehouses w ON w.id=o.warehouse_id AND w.name=CAST(:prefix AS text)
-- один учебный пользователь с номером 200 назначается курьером
JOIN users courier ON courier.email = CAST(:prefix AS text) || '-200@example.com' WHERE o.status='delivered';

-- пользователю с номером 200 назначаем courier, остальным customer
INSERT INTO user_roles(user_id,role_id)
SELECT u.id, r.id FROM users u CROSS JOIN roles r
WHERE split_part(u.email,'@',1) ~ :email_pattern
AND r.code=CASE WHEN u.email=CAST(:prefix AS text) || '-200@example.com' THEN 'courier' ELSE 'customer' END;

-- заполняем резерв по всем учебным заказам, которые ещё не выданы
UPDATE stock s SET reserved=t.units
FROM (
    -- суммируем количество по каждой паре склад и товар
    SELECT o.warehouse_id, i.product_id, sum(i.quantity) AS units
    FROM orders o JOIN order_items i ON i.order_id=o.id
    JOIN warehouses w ON w.id=o.warehouse_id AND w.name=CAST(:prefix AS text)
    -- в резерв входят ожидающие оплаты и оплаченные заказы
    WHERE o.status IN ('awaiting_payment','paid') GROUP BY o.warehouse_id,i.product_id
) t
-- сопоставляем посчитанную сумму с нужной строкой остатка
WHERE s.warehouse_id=t.warehouse_id AND s.product_id=t.product_id;

-- создаём учебные принятые накладные, количество задаёт параметр receipts
INSERT INTO supplies(supplier_id,warehouse_id,document_number,supply_date,status,received_at)
-- номер составляем из SEED- и порядкового номера, даты распределяем по году
SELECT supplier.id, w.id, 'SEED-' || n, date '2026-01-01'+ n % 365,'received',
       timestamptz '2026-01-01 09:00:00+00' + make_interval(days => n % 365)
FROM suppliers supplier CROSS JOIN warehouses w CROSS JOIN generate_series(1, :receipts) n
WHERE supplier.name=CAST(:prefix AS text) AND w.name=CAST(:prefix AS text);

-- создаём одну товарную позицию каждой накладной, по 100 единиц
INSERT INTO supply_items(supply_id,product_id,quantity,unit_price)
-- закупочная цена равна 70 процентам цены продажи, round округляет до двух знаков
SELECT s.id,p.id,100,round(p.price*0.70,2)
FROM supplies s JOIN warehouses w ON w.id=s.warehouse_id AND w.name=CAST(:prefix AS text)
-- для каждой накладной отдельно выбираем один товар из учебного каталога
CROSS JOIN LATERAL (
    SELECT p.id, p.price FROM products p JOIN categories c ON c.id=p.category_id
    -- OFFSET пропускает строки по остатку от ID накладной, LIMIT 1 берёт один товар
    WHERE c.name=CAST(:prefix AS text) ORDER BY p.id OFFSET (s.id % 100) LIMIT 1
) p;
