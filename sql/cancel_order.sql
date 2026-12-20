-- отмена заказа, на вход ID заказа и ID покупателя
CREATE FUNCTION cancel_order(p_order integer, p_customer integer)
-- void означает, что функция не возвращает значение
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    -- %ROWTYPE позволяет хранить всю строку таблицы orders
    current_order orders%ROWTYPE;
    item record;
BEGIN
    -- ищем заказ именно этого покупателя и сохраняем строку в current_order
    SELECT * INTO current_order FROM orders
    -- FOR UPDATE блокирует заказ до конца транзакции, чтобы одновременно его не оплатили
    WHERE id = p_order AND customer_id = p_customer FOR UPDATE;
    -- если заказ не найден, выбрасываем ошибку
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'P1001', MESSAGE = 'Заказ не найден';
    END IF;
    -- если заказ уже отменён, повторный запрос ничего не меняет
    IF current_order.status = 'cancelled' THEN
        RETURN;
    END IF;
    -- отменить можно только заказ, который ещё не оплачен
    IF current_order.status <> 'awaiting_payment' THEN
        RAISE EXCEPTION USING ERRCODE = 'P1004', MESSAGE = 'Отменить можно только неоплаченный заказ';
    END IF;

    -- перебираем позиции заказа по ID товара в одном порядке
    FOR item IN SELECT product_id, quantity FROM order_items WHERE order_id = p_order ORDER BY product_id
    LOOP
        -- освобождаем резерв, физическое количество товара сохраняется
        UPDATE stock SET reserved = reserved - item.quantity
        WHERE warehouse_id = current_order.warehouse_id AND product_id = item.product_id
          -- проверяем, что резерв достаточный и после вычитания не станет отрицательным
          AND reserved >= item.quantity;
        -- если остаток не обновился, отмена невозможна и транзакция откатится
        IF NOT FOUND THEN
            RAISE EXCEPTION USING ERRCODE = 'P1004', MESSAGE = 'Резерв заказа не найден';
        END IF;
    END LOOP;
    -- когда освободили резерв всех позиций, меняем статус заказа
    UPDATE orders SET status = 'cancelled' WHERE id = p_order;
END;
$$;
