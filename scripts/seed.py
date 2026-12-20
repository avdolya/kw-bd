"""Load synthetic business data using the migrations account."""

import argparse
from pathlib import Path
import re

from sqlalchemy import create_engine, text

from core.models.db_helper import db_helper

SQL = Path(__file__).resolve().parents[1] / "sql"


def populate(connection, prefix, orders):
    if not re.fullmatch(r"[a-z0-9-]{1,36}", prefix):
        raise ValueError("Префикс должен состоять из 1–36 строчных латинских букв, цифр или дефисов")
    if connection.scalar(text("SELECT 1 FROM categories WHERE name=:prefix"), {"prefix": prefix}):
        raise ValueError("Этот набор уже существует. Выберите другой префикс или пустую базу.")
    arguments = dict(prefix=prefix, email_pattern=rf"^{prefix}-[0-9]+$", orders=orders, receipts=max(100, orders // 5))
    for statement in (SQL / "seed.sql").read_text().split(";"):
        if statement.strip():
            connection.execute(text(statement), arguments)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=("demo", "performance"), default="demo")
    parser.add_argument("--prefix")
    args = parser.parse_args()
    size = 1000 if args.size == "demo" else 100000
    engine = create_engine(db_helper.engine.url)
    try:
        with engine.begin() as connection:
            populate(connection, args.prefix or f"seed-{args.size}", size)
    finally:
        engine.dispose()
    print(f"Загружено заказов: {size}. Также добавлены позиции заказов, оплаты, поставки и остатки.")


if __name__ == "__main__":
    main()
