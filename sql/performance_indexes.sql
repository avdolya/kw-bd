-- составной B-tree индекс для истории заказов, сначала находим покупателя, затем читаем заказы по дате и ID от новых к старым
CREATE INDEX ix_orders_customer_history ON orders (customer_id, created_at DESC, id DESC);
-- B-tree индекс для отбора оплат за нужный период
CREATE INDEX ix_payments_paid_at ON payments (paid_at);
-- частичный B-tree индекс по дате поставки, в индекс попадают только принятые накладные
CREATE INDEX ix_supplies_received_date ON supplies (supply_date) WHERE status = 'received';
