-- офрмление заказа
-- На вход принимаем три параметра: ID покупателя, ID адреса доставки, JSON со списком товаров и количеством
CREATE FUNCTION reserve_order(p_customer integer, p_address integer, p_items jsonb)
-- plpgsql процедурный язык
RETURNS integer LANGUAGE plpgsql AS $$
-- оъявление переменных
DECLARE
    address_text text;
    warehouse integer;
    chosen integer;
    item record;
    order_number integer;
    product_count integer;
BEGIN
--проврека адреса
    SELECT address INTO address_text FROM addresses
    WHERE id = p_address AND customer_id = p_customer FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'P1001', MESSAGE = 'Адрес не найден';
    END IF;
--проверка корректности списка товаров в заказе.
    SELECT count(DISTINCT product_id) INTO product_count
-- преобразует JSON в набор строк, с которым можно работать через SQL jsonb_to_recordset
    FROM jsonb_to_recordset(p_items) AS requested(product_id integer, quantity integer)
    WHERE product_id > 0 AND quantity > 0;
    IF product_count = 0 OR product_count <> jsonb_array_length(p_items) THEN
        RAISE EXCEPTION USING ERRCODE = 'P1003', MESSAGE = 'Некорректные позиции заказа';
    END IF;
-- перебираем склады, на которых хватает всех товаров заказа
    FOR warehouse IN
        SELECT s.warehouse_id
        FROM stock s
        -- преобразуем JSON со списком товаров в набор строк
        -- и соединяем его с таблицей остатков по ID товара
        JOIN jsonb_to_recordset(p_items) AS r(product_id integer, quantity integer)
          ON r.product_id = s.product_id
        -- проверяем, хватает ли доступного количества товара
        WHERE s.quantity - s.reserved >= r.quantity
        GROUP BY s.warehouse_id
        -- оставляем только склады, на которых хватает
        -- всех товаров заказа
        HAVING count(*) = product_count
        ORDER BY s.warehouse_id
    LOOP
        BEGIN
            FOR item IN
                SELECT * FROM jsonb_to_recordset(p_items) AS r(product_id integer, quantity integer)
                ORDER BY product_id
            LOOP
                -- UPDATE блокирует строку и повторно проверяет условие после ожидания
                -- Увеличиваем резерв товара на выбранном складе
                UPDATE stock SET reserved = reserved + item.quantity
                WHERE warehouse_id = warehouse AND product_id = item.product_id
                -- повторно проверяем доступное количество,
                -- поскольку другой покупатель мог успеть
                -- зарезервировать этот товар.
                  AND quantity - reserved >= item.quantity;
                -- если UPDATE не обновил ни одной строки,
                -- значит, зарезервировать товар не получилось
                IF NOT FOUND THEN
                    RAISE EXCEPTION USING ERRCODE = 'P1002', MESSAGE = 'Недостаточно товара';
                END IF;
            END LOOP;
            chosen := warehouse;
            EXIT;
        EXCEPTION WHEN SQLSTATE 'P1002' THEN
            -- откат изменений этого склада перед проверкой следующего.
            NULL;
        END;
    END LOOP;

-- если не удалось выбрать ни одного склада
-- сообщаем об отсутствии необходимого запаса
    IF chosen IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'P1002', MESSAGE = 'Нет склада со всеми товарами';
    END IF;

-- созд заказ 
    INSERT INTO orders (customer_id, address_id, shipping_address, warehouse_id)
    VALUES (p_customer, p_address, address_text, chosen) RETURNING id INTO order_number;
-- созд позиции заказа
    INSERT INTO order_items (order_id, product_id, quantity, unit_price)
    SELECT order_number, p.id, r.quantity, p.price
    FROM jsonb_to_recordset(p_items) AS r(product_id integer, quantity integer)
    JOIN products p ON p.id = r.product_id;
    RETURN order_number;
END;
$$;
