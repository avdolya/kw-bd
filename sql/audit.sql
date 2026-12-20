-- общий журнал изменений заголовков заказов и накладных
CREATE TABLE audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- entity хранит имя таблицы, row_id хранит ID изменённой строки
    entity text NOT NULL,
    row_id integer NOT NULL,
    -- CHECK разрешает только три типа операций
    operation text NOT NULL CHECK (operation IN ('INSERT', 'UPDATE', 'DELETE')),
    -- время записи события выставляет PostgreSQL
    changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    -- ID пользователя приложения, может отсутствовать при прямом SQL
    actor_id integer,
    -- снимки строки до и после изменения сохраняются как JSONB
    previous jsonb,
    current jsonb
);

-- одна функция аудита для двух таблиц, её вызывает PostgreSQL через триггер
CREATE FUNCTION audit_document() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
-- фиксируем путь поиска объектов, функция работает с правами владельца
SET search_path = pg_catalog, public, pg_temp AS $$
BEGIN
    -- если UPDATE не изменил ни одного значения строки, в журнал ничего не пишем
    IF TG_OP = 'UPDATE' AND NEW IS NOT DISTINCT FROM OLD THEN
        RETURN NULL;
    END IF;
    -- записываем событие аудита в той же транзакции, что и изменение документа
    INSERT INTO public.audit_log (entity, row_id, operation, actor_id, previous, current)
    -- TG_TABLE_NAME имя таблицы, TG_OP тип операции, NEW и OLD новые и старые данные
    VALUES (TG_TABLE_NAME, coalesce(NEW.id, OLD.id), TG_OP,
            -- читаем ID пользователя из shop.actor, если его нет, сохраняем NULL
            nullif(current_setting('shop.actor', true), '')::integer,
            -- превращаем старую и новую строку в JSONB
            to_jsonb(OLD), to_jsonb(NEW));
    -- для AFTER-триггера возвращаемое значение не влияет на изменённую строку
    RETURN NULL;
END;
$$;

-- после INSERT, UPDATE или DELETE заказа вызываем функцию аудита для каждой строки
CREATE TRIGGER audit_orders AFTER INSERT OR UPDATE OR DELETE ON orders
FOR EACH ROW EXECUTE FUNCTION audit_document();
-- то же самое для заголовков накладных
CREATE TRIGGER audit_supplies AFTER INSERT OR UPDATE OR DELETE ON supplies
FOR EACH ROW EXECUTE FUNCTION audit_document();

-- функция проверки допустимых переходов статуса заказа
CREATE FUNCTION enforce_order_transition() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- если статус изменился, проверяем пару старого и нового статуса
    IF NEW.status <> OLD.status AND (OLD.status, NEW.status) NOT IN (
        ('awaiting_payment', 'paid'), ('awaiting_payment', 'cancelled'),
        ('paid', 'in_delivery'), ('in_delivery', 'delivered')
    ) THEN
        -- если переход запрещён, отклоняем UPDATE с ошибкой ограничения
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Недопустимый переход статуса заказа';
    END IF;
    -- если переход разрешён, возвращаем новую строку для обновления
    RETURN NEW;
END;
$$;
-- BEFORE UPDATE OF status проверяет переход перед обновлением статуса
CREATE TRIGGER guard_order_status BEFORE UPDATE OF status ON orders
FOR EACH ROW EXECUTE FUNCTION enforce_order_transition();
