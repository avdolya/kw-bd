"""Install grants using the migration account. API connects as shop_api."""

import os

from psycopg import sql
from sqlalchemy import create_engine

from core.config import settings
from core.models.db_helper import db_helper


def main():
    password = os.environ.get("APP_DB_PASSWORD")
    if not password or password == settings.db_password or password == "replace_with_a_different_api_password":
        raise SystemExit("Задайте отдельный APP_DB_PASSWORD в .env")

    engine = create_engine(db_helper.engine.url)
    try:
        with engine.begin() as connection:
            raw = connection.connection.driver_connection
            if not connection.exec_driver_sql("SELECT 1 FROM pg_roles WHERE rolname='shop_api'").scalar():
                raw.execute("CREATE ROLE shop_api LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT")
            raw.execute(sql.SQL("ALTER ROLE shop_api PASSWORD {}").format(sql.Literal(password)))
            raw.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO shop_api").format(sql.Identifier(settings.db_name)))
            raw.execute(sql.SQL("REVOKE TEMP ON DATABASE {} FROM PUBLIC").format(sql.Identifier(settings.db_name)))
            raw.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            raw.execute("GRANT USAGE ON SCHEMA public TO shop_api")
            raw.execute("""
                GRANT SELECT, INSERT, UPDATE, DELETE ON categories, products, warehouses, suppliers TO shop_api;
                GRANT SELECT, INSERT, UPDATE ON stock, supplies, users, user_sessions, customers, orders, deliveries, addresses TO shop_api;
                GRANT SELECT, INSERT ON supply_items, order_items, payments TO shop_api;
                GRANT SELECT, INSERT, DELETE ON user_roles TO shop_api;
                GRANT DELETE ON addresses TO shop_api;
                GRANT SELECT ON roles, v_available_stock, v_order_summary, mv_daily_sales TO shop_api;
                GRANT USAGE ON SEQUENCE categories_id_seq, products_id_seq, warehouses_id_seq,
                    suppliers_id_seq, supplies_id_seq, supply_items_id_seq, users_id_seq, addresses_id_seq,
                    orders_id_seq TO shop_api;
                REVOKE EXECUTE ON FUNCTION reserve_order(integer, integer, jsonb),
                    cancel_order(integer, integer) FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION reserve_order(integer, integer, jsonb),
                    cancel_order(integer, integer), refresh_daily_sales() TO shop_api;
            """)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
